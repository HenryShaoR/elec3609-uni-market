import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db.models import Avg
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


def generate_token():
    return secrets.token_urlsafe(32)


def generate_code():
    return f'{secrets.randbelow(1000000):06d}'


class User(AbstractUser):
    email = models.EmailField('educational email', unique=True)
    display_name = models.CharField(max_length=60, blank=True)
    is_email_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)

    REQUIRED_FIELDS = ['email']

    class Meta:
        db_table = 'accounts_user'

    def __str__(self):
        return self.username

    def mark_email_verified(self):
        self.is_email_verified = True
        self.email_verified_at = timezone.now()
        self.save(update_fields=['is_email_verified', 'email_verified_at'])

    @property
    def can_trade(self):
        return self.is_active and self.is_email_verified


class EmailVerificationToken(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='verification_tokens',
    )
    token = models.CharField(max_length=64, unique=True, default=generate_token)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.username} ({self.token[:8]}...)'

    def save(self, *args, **kwargs):
        if not self.expires_at:
            self.expires_at = timezone.now() + timezone.timedelta(
                hours=settings.EMAIL_VERIFICATION_TTL_HOURS
            )
        super().save(*args, **kwargs)

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_usable(self):
        return self.used_at is None and not self.is_expired

    def consume(self):
        self.used_at = timezone.now()
        self.save(update_fields=['used_at'])

    @classmethod
    def issue_for(cls, user):
        cls.objects.filter(user=user, used_at__isnull=True).update(used_at=timezone.now())
        return cls.objects.create(user=user)


class PasswordResetCode(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reset_codes',
    )
    code_hash = models.CharField(max_length=128)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    ticket = models.CharField(max_length=64, unique=True, null=True, blank=True)
    ticket_expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.username} ({self.created_at:%Y-%m-%d %H:%M})'

    def save(self, *args, **kwargs):
        if not self.expires_at:
            self.expires_at = timezone.now() + timezone.timedelta(
                minutes=settings.PASSWORD_RESET_CODE_TTL_MINUTES
            )
        super().save(*args, **kwargs)

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_exhausted(self):
        return self.attempts >= settings.PASSWORD_RESET_MAX_ATTEMPTS

    @property
    def is_usable(self):
        return self.used_at is None and not self.is_expired and not self.is_exhausted

    def matches(self, code):
        return check_password(code, self.code_hash)

    def record_attempt(self):
        self.attempts += 1
        self.save(update_fields=['attempts'])

    def issue_ticket(self):
        self.ticket = generate_token()
        self.ticket_expires_at = timezone.now() + timezone.timedelta(
            minutes=settings.PASSWORD_RESET_TICKET_TTL_MINUTES
        )
        self.save(update_fields=['ticket', 'ticket_expires_at'])
        return self.ticket

    @property
    def ticket_is_usable(self):
        return (
            self.used_at is None
            and self.ticket_expires_at is not None
            and timezone.now() < self.ticket_expires_at
        )

    def consume(self):
        self.used_at = timezone.now()
        self.ticket = None
        self.save(update_fields=['used_at', 'ticket'])

    @classmethod
    def issue_for(cls, user):
        cls.objects.filter(user=user, used_at__isnull=True).update(
            used_at=timezone.now(), ticket=None
        )
        code = generate_code()
        record = cls.objects.create(user=user, code_hash=make_password(code))
        return record, code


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
    score = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['subject', 'rater'], name='one_rating_per_pair'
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

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications'
    )
    kind = models.CharField(max_length=32, choices=Kind.choices)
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
