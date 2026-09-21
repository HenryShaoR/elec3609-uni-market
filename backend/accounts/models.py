import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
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

    REQUIRED_FIELDS = ['email']

    class Meta:
        db_table = 'accounts_user'

    def __str__(self):
        return self.username

    @property
    def can_trade(self):
        return self.is_active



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
