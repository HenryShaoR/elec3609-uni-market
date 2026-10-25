import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.utils import timezone


def generate_token():
    return secrets.token_urlsafe(32)


def generate_code():
    return f'{secrets.randbelow(1000000):06d}'


class User(AbstractUser):
    email = models.EmailField('educational email', unique=True)
    display_name = models.CharField(max_length=60, blank=True)
    stripe_account_id = models.CharField(max_length=100, blank=True)
    balance = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    REQUIRED_FIELDS = ['email']

    class Meta:
        db_table = 'accounts_user'

    def __str__(self):
        return self.username

    @property
    def can_trade(self):
        return self.is_active

    @property
    def sold_count(self):
        return self.listings.filter(status='sold').count()

    @property
    def rating_summary(self):
        # Reuse one aggregate query across rating fields on this user instance.
        cached = getattr(self, '_rating_summary', None)
        if cached is None:
            cached = Rating.summary_for(self)
            self._rating_summary = cached
        return cached

    def clean(self):
        super().clean()
        if self.is_staff:
            self.stripe_account_id = ''
            self.balance = 0

    def save(self, *args, **kwargs):
        # Staff accounts cannot retain trading funds, including on partial saves.
        if self.is_staff:
            self.stripe_account_id = ''
            self.balance = 0
            if 'update_fields' in kwargs and kwargs['update_fields'] is not None:
                fields = set(kwargs['update_fields'])
                fields.update({'stripe_account_id', 'balance'})
                kwargs['update_fields'] = list(fields)
        super().save(*args, **kwargs)


class Rating(models.Model):
    subject = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ratings_received',
    )
    rater = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ratings_given',
    )
    order = models.OneToOneField(
        'orders.Order',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='rating',
    )
    score = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['order'],
                condition=models.Q(order__isnull=False),
                name='one_rating_per_order',
            ),
            models.UniqueConstraint(
                fields=['subject', 'rater'],
                condition=models.Q(order__isnull=True),
                name='one_rating_per_pair',
            ),
            models.CheckConstraint(
                condition=models.Q(score__gte=1) & models.Q(score__lte=5),
                name='rating_score_between_1_and_5',
            ),
            models.CheckConstraint(
                condition=~models.Q(subject=models.F('rater')),
                name='cannot_rate_yourself',
            ),
        ]

    def __str__(self):
        return f'{self.subject.username} <- {self.score}'

    @staticmethod
    def summary_for(user):
        result = Rating.objects.filter(subject=user).aggregate(
            average=Avg('score'), total=models.Count('id')
        )
        average = result['average']
        return {
            'average': round(average, 1) if average is not None else None,
            'count': result['total'],
        }


class Notification(models.Model):
    class Kind(models.TextChoices):
        SAVED_RESERVED = 'saved_reserved', 'Saved item reserved'
        SAVED_SOLD = 'saved_sold', 'Saved item sold'
        ORDER_PLACED = 'order_placed', 'Listing reserved'
        ORDER_PAID = 'order_paid', 'Order paid'
        ORDER_CANCELLED = 'order_cancelled', 'Reservation cancelled'
        ORDER_EXPIRED = 'order_expired', 'Reservation expired'
        TICKET_RESOLVED = 'ticket_resolved', 'Ticket resolved'
        HIGH_RISK_LISTING = 'high_risk_listing', 'High risk listing alert'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications'
    )
    kind = models.CharField(max_length=64)
    title = models.CharField(max_length=140)
    body = models.CharField(max_length=300, blank=True)
    product = models.ForeignKey(
        'catalog.Product', on_delete=models.CASCADE, null=True, blank=True,
        related_name='notifications',
    )
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'read_at'])]

    def __str__(self):
        return f'{self.user.username}: {self.title}'

    @property
    def is_read(self):
        return self.read_at is not None

    def mark_read(self):
        if self.read_at is None:
            self.read_at = timezone.now()
            self.save(update_fields=['read_at'])
