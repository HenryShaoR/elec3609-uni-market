from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone
from django.utils.text import slugify


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=70, unique=True, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['position', 'name']
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Tag(models.Model):
    name = models.CharField(max_length=40, unique=True)
    slug = models.SlugField(max_length=50, unique=True, blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class ProductQuerySet(models.QuerySet):
    def deleted(self):
        return self.filter(is_deleted=True)


class LiveProductManager(models.Manager.from_queryset(ProductQuerySet)):
    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class Product(models.Model):
    class Condition(models.TextChoices):
        NEW = 'new', 'New'
        LIKE_NEW = 'like_new', 'Like new'
        GOOD = 'good', 'Good'
        FAIR = 'fair', 'Fair'

    class Status(models.TextChoices):
        AVAILABLE = 'available', 'Available'
        RESERVED = 'reserved', 'Reserved'
        SOLD = 'sold', 'Sold'

    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='listings'
    )
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name='products'
    )
    tags = models.ManyToManyField(Tag, related_name='products', blank=True)

    title = models.CharField(max_length=120)
    description = models.TextField(max_length=4000)
    price = models.DecimalField(
        max_digits=9, decimal_places=2, validators=[MinValueValidator(0)]
    )
    condition = models.CharField(max_length=10, choices=Condition.choices)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.AVAILABLE
    )

    allows_pickup = models.BooleanField(default=True)
    allows_delivery = models.BooleanField(default=False)
    delivery_fee = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )

    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = LiveProductManager()
    all_objects = models.Manager()

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['is_deleted', 'status', '-created_at']),
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['category', 'status']),
            models.Index(fields=['price']),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(allows_pickup=True) | models.Q(allows_delivery=True),
                name='product_offers_a_trade_method',
            ),
            models.CheckConstraint(
                condition=models.Q(allows_delivery=True) | models.Q(delivery_fee__isnull=True),
                name='delivery_fee_needs_delivery',
            ),
        ]

    def __str__(self):
        return self.title

    @property
    def is_available(self):
        return self.status == self.Status.AVAILABLE

    def take_down(self):
        from accounts.models import Notification
        from core.websockets import send_badge_update
        from orders.models import Order

        with transaction.atomic():
            product = Product.all_objects.select_for_update().get(pk=self.pk)
            if product.is_deleted:
                return 0

            # If the product is sold: keep it on the list (no 404), notify the purchaser
            if product.status == self.Status.SOLD:
                sold_orders = Order.objects.filter(
                    product=product,
                    status__in=[Order.Status.PAID, Order.Status.COMPLETED],
                ).select_related('buyer')
                for order in sold_orders:
                    Notification.objects.create(
                        user_id=order.buyer_id,
                        kind='high_risk_listing',
                        title=f'Important notice regarding {product.title}',
                        body=(
                            f'A listing you purchased ("{product.title}", Order {order.number}) '
                            'has been flagged by administrators. If you have concerns, '
                            'you can submit a report regarding this order.'
                        ),
                        product=product,
                    )
                    send_badge_update(order.buyer_id)
                return 0

            held = list(
                Order.objects.select_for_update().filter(
                    product=product, status=Order.Status.PENDING
                )
            )
            now = timezone.now()
            for order in held:
                order.status = Order.Status.CANCELLED
                order.closed_at = now
                order.save(update_fields=['status', 'closed_at'])
                Notification.objects.create(
                    user_id=order.buyer_id,
                    kind=Notification.Kind.ORDER_CANCELLED,
                    title=f'Reservation {order.number} was cancelled',
                    body=(
                        'UniMarket removed this listing, so your reservation has '
                        'been released and you are free to reserve something else.'
                    ),
                    product_id=product.id,
                )
                send_badge_update(order.buyer_id)
            if held:
                product.status = self.Status.AVAILABLE
                product.save(update_fields=['status', 'updated_at'])
                self.status = product.status

            product.soft_delete()
            self.is_deleted = True
            self.deleted_at = product.deleted_at
        return len(held)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=['is_deleted', 'deleted_at', 'updated_at'])
        return self

    def restore(self):
        from orders.models import Order

        with transaction.atomic():
            product = Product.all_objects.select_for_update().get(pk=self.pk)
            product.is_deleted = False
            product.deleted_at = None
            if (
                product.status == self.Status.RESERVED
                and not product.orders.filter(status=Order.Status.PENDING).exists()
            ):
                product.status = self.Status.AVAILABLE
            product.save(
                update_fields=['is_deleted', 'deleted_at', 'status', 'updated_at']
            )
            self.is_deleted = False
            self.deleted_at = None
            self.status = product.status
        return self

    @property
    def is_editable(self):
        return self.status != self.Status.SOLD


def product_image_path(instance, filename):
    pass


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name='images'
    )
    image = models.CharField(max_length=255)
    position = models.PositiveSmallIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['position', 'id']

    def __str__(self):
        return f'{self.product.title} #{self.position}'


class SavedProduct(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='saved_products'
    )
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name='saved_by'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'product'], name='one_save_per_user_and_product'
            ),
        ]

    def __str__(self):
        return f'{self.user.username} -> {self.product.title}'
