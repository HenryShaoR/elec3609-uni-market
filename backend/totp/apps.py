from django.apps import AppConfig


class TotpConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'totp'
    verbose_name = 'Time-based One-Time Password (TOTP)'
