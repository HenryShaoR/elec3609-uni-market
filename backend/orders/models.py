import secrets
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, models, transaction
from django.utils import timezone

from accounts.models import Notification
from catalog.models import Product
from core.websockets import send_badge_update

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
        stale = list(
            self.filter(status=Order.Status.PENDING, expires_at__lte=now)
            .select_related('product')
        )
        if not stale:
            return 0

        with transaction.atomic():
            Order.objects.filter(
                pk__in=[order.pk for order in stale], status=Order.Status.PENDING
            ).update(status=Order.Status.EXPIRED, closed_at=now)
            Product.objects.filter(
                pk__in=[order.product_id for order in stale],
                status=Product.Status.RESERVED,
            ).update(status=Product.Status.AVAILABLE, updated_at=now)
            Notification.objects.bulk_create([
                Notification(
                    user_id=user_id,
                    kind=Notification.Kind.ORDER_EXPIRED,
                    title=f'Reservation {order.number} expired',
                    body=f'{order.product.title} is back on the market.',
                    product_id=order.product_id,
                )
                for order in stale
                for user_id in (order.buyer_id, order.seller_id)
            ])
            for order in stale:
                send_badge_update(order.buyer_id, order.seller_id)
                
        return len(stale)


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending payment'
        PAID = 'paid', 'Paid'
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
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    price = models.DecimalField(max_digits=9, decimal_places=2)
    delivery_fee = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True
    )
    shipping_address = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True, blank=True)

    objects = OrderQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['buyer', '-created_at']),
            models.Index(fields=['seller', '-created_at']),
            models.Index(fields=['status', 'expires_at']),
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
    def place(cls, buyer, product_id, is_delivery=None):
        if getattr(buyer, 'is_staff', False):
            raise ReservationError(
                'Administrators cannot reserve or purchase listings.',
                reason='forbidden',
            )
        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=buyer.id)
            cls.objects.filter(
                models.Q(buyer=buyer) | models.Q(product_id=product_id)
            ).release_expired()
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
                Product.objects.select_for_update()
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
            order = cls.objects.create(
                product=product,
                buyer=buyer,
                seller_id=product.seller_id,
                price=product.price,
                delivery_fee=product.delivery_fee if is_delivery else None,
                expires_at=timezone.now() + ttl,
            )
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

    def mark_paid(self):
        if not self.is_open:
            raise ReservationError('This order is already closed.')
        if self.seconds_remaining == 0:
            raise ReservationError('This reservation has expired.')

        with transaction.atomic():
            self.status = self.Status.PAID
            self.closed_at = timezone.now()
            self.save(update_fields=['status', 'closed_at'])

            product = Product.all_objects.select_for_update().get(pk=self.product_id)
            if product.is_deleted:
                raise ReservationError('This listing has been removed.')
            product.status = Product.Status.SOLD
            product.save(update_fields=['status', 'updated_at'])

            Notification.objects.create(
                user_id=self.seller_id,
                kind=Notification.Kind.ORDER_PAID,
                title=f'{product.title} was paid for',
                body=f'Order {self.number} is settled. Arrange handover with the buyer.',
                product=product,
            )
            transaction.on_commit(
                lambda: send_badge_update(self.buyer_id, self.seller_id), robust=True
            )
        return self

    def cancel(self, by):
        if not self.is_open:
            raise ReservationError('This order is already closed.')

        with transaction.atomic():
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

    def complete(self, user):
        if self.status != self.Status.PAID:
            raise ReservationError('This order is not paid yet.')
        if self.buyer_id != user.id:
            raise ReservationError('Only the buyer can complete the order.')

        from payments.models import Transaction

        with transaction.atomic():
            Order.objects.select_for_update().get(pk=self.pk)
            seller = get_user_model().objects.select_for_update().get(pk=self.seller_id)
            
            self.status = self.Status.COMPLETED
            self.closed_at = timezone.now()
            self.save(update_fields=['status', 'closed_at'])

            seller.balance += self.total
            seller.save(update_fields=['balance'])

            Transaction.objects.create(
                user=seller,
                amount=self.total,
                type=Transaction.TransactionType.EARNING,
                description=f'Sale of {self.product.title}'
            )
            
            Notification.objects.create(
                user_id=seller.id,
                kind=Notification.Kind.ORDER_PLACED,
                title='Order completed',
                body=f'Order {self.number} has been completed. {self.total} has been added to your balance.',
                product=self.product,
            )
            
        return self
