import secrets
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, models, transaction
from django.utils import timezone

from accounts.models import Notification
from catalog.models import Product
from core.websockets import send_badge_update, send_order_update

NUMBER_ALPHABET = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ'
NUMBER_LENGTH = 8
NUMBER_ATTEMPTS = 8


class ReservationError(Exception):
    def __init__(self, message, reason='unavailable'):
        super().__init__(message)
        self.reason = reason


def build_number():
    body = ''.join(secrets.choice(NUMBER_ALPHABET) for _ in range(NUMBER_LENGTH))
    return f'UM-{body}'


class OrderQuerySet(models.QuerySet):
    def open(self):
        return self.filter(status=Order.Status.PENDING)

    def for_user(self, user):
        return self.filter(models.Q(buyer=user) | models.Q(seller=user))

    def release_expired(self):
        now = timezone.now()
        ids = list(self.filter(status=Order.Status.PENDING, expires_at__lte=now).order_by('product_id', 'pk').values_list('pk', flat=True))
        count = 0
        for pk in ids:
            with transaction.atomic():
                candidate = Order.objects.get(pk=pk)
                order = candidate._lock()
                # Checkout may have completed since the expiry scan.
                if order.status != Order.Status.PENDING or order.expires_at > now:
                    continue
                order.status = Order.Status.EXPIRED
                order.closed_at = now
                order.save(update_fields=['status', 'closed_at'])
                Product.all_objects.filter(pk=order.product_id, status=Product.Status.RESERVED).update(status=Product.Status.AVAILABLE, updated_at=now)
                Notification.objects.bulk_create([
                    Notification(
                        user_id=user_id, kind=Notification.Kind.ORDER_EXPIRED,
                        title=f'Reservation {order.number} expired',
                        body=f'{order.product.title} is back on the market.',
                        product_id=order.product_id,
                    ) for user_id in (order.buyer_id, order.seller_id)
                ])
                transaction.on_commit(lambda order=order: send_badge_update(order.buyer_id, order.seller_id), robust=True)
                count += 1
        return count


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending payment'
        PAID = 'paid', 'Paid'
        UNDER_REVIEW = 'under_review', 'Under review'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'
        EXPIRED = 'expired', 'Expired'
        REFUNDED = 'refunded', 'Refunded'

    number = models.CharField(max_length=16, unique=True, editable=False)
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name='orders'
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders'
    )
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='sales'
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING
    )
    price = models.DecimalField(max_digits=9, decimal_places=2)
    delivery_fee = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True
    )
    shipping_address = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True, blank=True)

    paid_at = models.DateTimeField(null=True, blank=True, editable=False)
    completion_due_at = models.DateTimeField(null=True, blank=True, editable=False)
    completion_remaining = models.DurationField(null=True, blank=True, editable=False)
    completion_paused_at = models.DateTimeField(null=True, blank=True, editable=False)

    objects = OrderQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['buyer', '-created_at']),
            models.Index(fields=['seller', '-created_at']),
            models.Index(fields=['status', 'expires_at']),
            models.Index(fields=['status', 'completion_due_at'], name='order_completion_due_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['product'],
                condition=models.Q(status='pending'),
                name='one_open_order_per_product',
            ),
            models.CheckConstraint(
                condition=~models.Q(buyer=models.F('seller')),
                name='buyer_is_not_the_seller',
            ),
        ]

    def __str__(self):
        return f'{self.number} ({self.get_status_display()})'

    def save(self, *args, **kwargs):
        if not self.number:
            for _ in range(NUMBER_ATTEMPTS):
                candidate = build_number()
                if not Order.objects.filter(number=candidate).exists():
                    self.number = candidate
                    break
            else:
                raise IntegrityError('Could not allocate an order number.')
        super().save(*args, **kwargs)
        # Publish changes only after the database transaction commits.
        number, buyer_id, seller_id = self.number, self.buyer_id, self.seller_id
        transaction.on_commit(
            lambda: send_order_update(number, buyer_id, seller_id), robust=True,
        )

    @property
    def total(self):
        return self.price + (self.delivery_fee or Decimal('0'))

    @property
    def is_open(self):
        return self.status == self.Status.PENDING

    @property
    def seconds_remaining(self):
        if not self.is_open:
            return 0
        return max(0, int((self.expires_at - timezone.now()).total_seconds()))

    @classmethod
    def place(cls, buyer, product_id, is_delivery=None, offer_id=None):
        if getattr(buyer, 'is_staff', False):
            raise ReservationError(
                'Administrators cannot reserve or purchase listings.',
                reason='forbidden',
            )
        with transaction.atomic():
            # Lock reservation/expiry products before the buyer quota row too:
            # a seller may also be buying while their sale is being settled.
            stale_products = cls.objects.filter(
                models.Q(buyer=buyer) | models.Q(product_id=product_id),
                status=cls.Status.PENDING, expires_at__lte=timezone.now(),
            ).values_list('product_id', flat=True)
            product_ids = set(stale_products) | {product_id}
            list(Product.all_objects.select_for_update().filter(pk__in=product_ids).order_by('pk'))
            # Serialize quota checks across this buyer's concurrent reservations.
            get_user_model().objects.select_for_update().get(pk=buyer.id)
            cls.objects.filter(
                models.Q(buyer=buyer) | models.Q(product_id=product_id)
            ).release_expired()
            offer = None
            if offer_id is not None:
                from chat.models import Offer
                offer = Offer.objects.select_for_update(of=('self',)).select_related(
                    'message__conversation', 'order',
                ).filter(pk=offer_id).first()
                if (
                    offer is None or offer.message.conversation.buyer_id != buyer.id
                    or offer.message.conversation.product_id != product_id
                ):
                    raise ReservationError('This offer is not available to you.', reason='invalid_offer')
                if offer.expires_at <= timezone.now():
                    raise ReservationError('This personalised offer has expired.', reason='offer_expired')
                if offer.order_id:
                    # Repeated acceptance reuses the pending reservation.
                    if offer.order.status == cls.Status.PENDING:
                        return offer.order
                    raise ReservationError('This personalised offer has already been used.', reason='offer_used')
            held = cls.objects.filter(buyer=buyer, status=cls.Status.PENDING).count()
            limit = settings.ORDER_MAX_OPEN_PER_USER
            if held >= limit:
                raise ReservationError(
                    f'You are already holding {held} '
                    f'{"listing" if held == 1 else "listings"}. '
                    f'Finish an existing order before reserving another.',
                    reason='limit_reached',
                )

            product = (
                Product.objects.select_for_update(of=('self',))
                .filter(pk=product_id)
                .select_related('seller')
                .first()
            )
            if product is None:
                raise ReservationError('That listing no longer exists.')
            if product.seller_id == buyer.id:
                raise ReservationError('You cannot reserve your own listing.')
            if not product.seller.can_trade:
                raise ReservationError('This seller is not trading at the moment.')
            if product.status != Product.Status.AVAILABLE:
                raise ReservationError('This listing is no longer available.')

            if cls.objects.filter(
                product=product, status=cls.Status.PENDING
            ).exists():
                raise ReservationError('This listing is already reserved.')

            # Infer the trade method only when the listing offers a single choice.
            if is_delivery is None:
                if product.allows_delivery and not product.allows_pickup:
                    is_delivery = True
                elif product.allows_pickup and not product.allows_delivery:
                    is_delivery = False
                elif product.allows_delivery and product.allows_pickup:
                    raise ReservationError('You must specify pickup or delivery.')
                else:
                    is_delivery = False

            if is_delivery and not product.allows_delivery:
                raise ReservationError('This listing does not offer delivery.')
            if not is_delivery and not product.allows_pickup:
                raise ReservationError('This listing does not offer face-to-face pickup.')

            ttl = timedelta(minutes=settings.ORDER_RESERVATION_TTL_MINUTES)
            # Preserve the offer price without extending its original deadline.
            order = cls.objects.create(
                product=product,
                buyer=buyer,
                seller_id=product.seller_id,
                price=offer.price if offer else product.price,
                delivery_fee=product.delivery_fee if is_delivery else None,
                expires_at=min(timezone.now() + ttl, offer.expires_at) if offer else timezone.now() + ttl,
            )
            if offer:
                offer.order = order
                offer.save(update_fields=['order'])
                from chat.offers import broadcast_offer_update
                transaction.on_commit(lambda: broadcast_offer_update(offer), robust=True)
            product.status = Product.Status.RESERVED
            product.save(update_fields=['status', 'updated_at'])
            Notification.objects.create(
                user_id=product.seller_id,
                kind=Notification.Kind.ORDER_PLACED,
                title=f'{product.title} was reserved',
                body=f'Order {order.number} is waiting for payment.',
                product=product,
            )
        return order

    def _lock(self):
        # All payment, ticket and completion paths lock product -> order -> user.
        # The product lock also serializes ticket insertion before it has a row.
        Product.all_objects.select_for_update().get(pk=self.product_id)
        return Order.objects.select_for_update().get(pk=self.pk)

    @property
    def completion_seconds_remaining(self):
        if self.status not in (self.Status.PAID, self.Status.UNDER_REVIEW):
            return None
        if self.completion_paused_at and self.completion_remaining is not None:
            return max(0, int(self.completion_remaining.total_seconds()))
        if self.completion_due_at:
            return max(0, int((self.completion_due_at - timezone.now()).total_seconds()))
        return None

    def sync_completion_timer(self, now=None):
        """Called with product and order locked, after a ticket mutation/payment."""
        from moderation.models import Report

        if self.status not in (self.Status.PAID, self.Status.UNDER_REVIEW):
            return
        now = now or timezone.now()
        unresolved = Report.objects.filter(order_id=self.pk, status__in=Report.OPEN_STATUSES).exists()
        # Open tickets freeze the remaining time; the last closure resumes it.
        if unresolved:
            if self.completion_paused_at is None:
                self.completion_remaining = (
                    max(timedelta(0), self.completion_due_at - now)
                    if self.completion_due_at else self.completion_remaining
                )
                self.completion_paused_at = now
                self.completion_due_at = None
            self.status = self.Status.UNDER_REVIEW
        else:
            if self.completion_paused_at is not None:
                self.completion_due_at = (
                    now + self.completion_remaining
                    if self.completion_remaining is not None else None
                )
                self.completion_paused_at = None
                self.completion_remaining = None
            self.status = self.Status.PAID
        self.save(update_fields=['status', 'completion_due_at', 'completion_remaining', 'completion_paused_at'])

    def mark_paid(self):
        with transaction.atomic():
            locked = self._lock()
            if locked.status in (self.Status.PAID, self.Status.UNDER_REVIEW, self.Status.COMPLETED):
                self.refresh_from_db()
                return self
            now = timezone.now()
            if not locked.is_open:
                raise ReservationError('This order is already closed.')
            if locked.expires_at <= now:
                raise ReservationError('This reservation has expired.')
            product = Product.all_objects.get(pk=locked.product_id)
            if product.is_deleted:
                raise ReservationError('This listing has been removed.')
            # Persist payment, the completion deadline and the sold listing together.
            locked.status = self.Status.PAID
            locked.closed_at = locked.paid_at = now
            locked.completion_due_at = now + timedelta(hours=168)
            locked.save(update_fields=['status', 'closed_at', 'paid_at', 'completion_due_at'])
            locked.sync_completion_timer(now)
            product.status = Product.Status.SOLD
            product.save(update_fields=['status', 'updated_at'])
            Notification.objects.create(
                user_id=locked.seller_id,
                kind=Notification.Kind.ORDER_PAID,
                title=f'{product.title} was paid for',
                body=f'Order {locked.number} is settled. Arrange handover with the buyer.',
                product=product,
            )
            transaction.on_commit(
                lambda: send_badge_update(locked.buyer_id, locked.seller_id), robust=True
            )
            self.refresh_from_db()
        return self

    def cancel(self, by):
        with transaction.atomic():
            self._lock()
            self.refresh_from_db()
            if not self.is_open:
                raise ReservationError('This order is already closed.')
            if by.id not in (self.buyer_id, self.seller_id):
                raise ReservationError('Only the buyer or seller can cancel the order.')
            self.status = self.Status.CANCELLED
            self.closed_at = timezone.now()
            self.save(update_fields=['status', 'closed_at'])

            Product.objects.filter(
                pk=self.product_id, status=Product.Status.RESERVED
            ).update(status=Product.Status.AVAILABLE, updated_at=self.closed_at)

            recipient = self.seller_id if by.id == self.buyer_id else self.buyer_id
            side = 'buyer' if by.id == self.buyer_id else 'seller'
            Notification.objects.create(
                user_id=recipient,
                kind=Notification.Kind.ORDER_CANCELLED,
                title=f'Reservation {self.number} was cancelled',
                body=f'The {side} cancelled it, so the listing is available again.',
                product_id=self.product_id,
            )
            send_badge_update(self.buyer_id, self.seller_id)
        return self

    def complete(self, user=None, *, automatic=False, after_review=False):
        """Exactly-once settlement shared by buyer confirmation and the worker."""
        from moderation.models import Report
        from payments.models import Transaction

        with transaction.atomic():
            locked = self._lock()
            if not automatic and not after_review and (user is None or locked.buyer_id != user.id):
                raise ReservationError('Only the buyer can complete the order.')
            if locked.status == self.Status.COMPLETED:
                self.refresh_from_db()
                return False if automatic or after_review else self
            if locked.status not in (self.Status.PAID, self.Status.UNDER_REVIEW):
                if automatic or after_review:
                    return False
                raise ReservationError('This order is not paid yet.')
            if Report.objects.filter(order_id=locked.pk, status__in=Report.OPEN_STATUSES).exists():
                if automatic or after_review:
                    return False
                raise ReservationError('This order is under review while tickets remain unresolved.')
            now = timezone.now()
            # Legacy orders without a recorded deadline cannot settle automatically.
            if automatic and (
                locked.status != self.Status.PAID or locked.paid_at is None
                or locked.completion_paused_at is not None
                or locked.completion_due_at is None or locked.completion_due_at > now
            ):
                return False
            # Commit completion and seller credit together to prevent repeat payouts.
            seller = get_user_model().objects.select_for_update().get(pk=locked.seller_id)
            locked.status = self.Status.COMPLETED
            locked.closed_at = now
            locked.completion_due_at = None
            locked.completion_paused_at = None
            locked.completion_remaining = None
            locked.save(update_fields=[
                'status', 'closed_at', 'completion_due_at',
                'completion_paused_at', 'completion_remaining',
            ])
            seller.balance += locked.total
            seller.save(update_fields=['balance'])
            Transaction.objects.create(
                user=seller, order=locked, amount=locked.total,
                type=Transaction.TransactionType.EARNING,
                description=f'Sale of {locked.product.title}',
            )
            Notification.objects.create(
                user_id=seller.id, kind=Notification.Kind.ORDER_PLACED,
                title='Order completed',
                body=f'Order {locked.number} has been completed. {locked.total} has been added to your balance.',
                product_id=locked.product_id,
            )
            self.refresh_from_db()
        return True if automatic or after_review else self
