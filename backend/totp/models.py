from django.conf import settings
from django.db import models
from django.utils import timezone

from .services import (
    build_otpauth_uri,
    generate_totp_secret,
    get_totp_token,
    verify_totp_token,
)


class TOTPDevice(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='totp_device',
    )
    secret = models.CharField(max_length=64)
    is_confirmed = models.BooleanField(
        default=False,
        help_text='Indicates whether the user has successfully confirmed this device.',
    )
    last_verified_step = models.BigIntegerField(
        null=True,
        blank=True,
        help_text='Counter step of the most recently verified token to prevent replay attacks.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'totp_device'
        verbose_name = 'TOTP Device'
        verbose_name_plural = 'TOTP Devices'

    def __str__(self):
        return f'TOTPDevice(user_id={self.user_id}, confirmed={self.is_confirmed})'

    def get_otpauth_url(self, issuer: str = 'UniMarket') -> str:
        account_name = self.user.username or self.user.email
        return build_otpauth_uri(
            secret=self.secret,
            account_name=account_name,
            issuer=issuer,
        )

    def generate_token(self) -> str:
        """Return the current valid 6-digit TOTP token."""
        return get_totp_token(self.secret)

    def verify_token(
        self,
        token: str | int,
        window: int = 1,
        timestamp: float | None = None,
    ) -> tuple[bool, str]:
        """
        Verify the given token against the device secret.
        Guards against replay attacks and updates confirmation and last used timestamps.
        """
        is_valid, matched_step = verify_totp_token(
            secret=self.secret,
            token=token,
            window=window,
            timestamp=timestamp,
        )
        if not is_valid:
            return False, 'Invalid or expired TOTP token.'

        if self.last_verified_step is not None and matched_step <= self.last_verified_step:
            return False, 'Token has already been used. Please wait for the next token.'

        self.last_verified_step = matched_step
        self.is_confirmed = True
        self.last_used_at = timezone.now()
        self.save(update_fields=['last_verified_step', 'is_confirmed', 'last_used_at', 'updated_at'])
        return True, 'Token verified successfully.'

    @classmethod
    def create_or_regenerate(cls, user) -> 'TOTPDevice':
        """
        Create a new device or regenerate the secret for an existing device.
        """
        new_secret = generate_totp_secret()
        device, created = cls.objects.get_or_create(
            user=user,
            defaults={'secret': new_secret, 'is_confirmed': False},
        )
        if not created:
            # A replacement secret requires fresh confirmation and replay tracking.
            device.secret = new_secret
            device.is_confirmed = False
            device.last_verified_step = None
            device.save(update_fields=['secret', 'is_confirmed', 'last_verified_step', 'updated_at'])
        return device
