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
