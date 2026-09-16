import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

SPECIAL_CHARACTERS = r'!@#$%^&*()_+-=[]{};:\'",.<>/?\\|`~'


class UppercaseValidator:
    code = 'password_no_upper'

    def validate(self, password, user=None):
        if not re.search(r'[A-Z]', password):
            raise ValidationError(self.get_help_text(), code=self.code)

    def get_help_text(self):
        return _('Password must contain at least one uppercase letter.')


class LowercaseValidator:
    code = 'password_no_lower'

    def validate(self, password, user=None):
        if not re.search(r'[a-z]', password):
            raise ValidationError(self.get_help_text(), code=self.code)

    def get_help_text(self):
        return _('Password must contain at least one lowercase letter.')


class DigitValidator:
    code = 'password_no_digit'

    def validate(self, password, user=None):
        if not re.search(r'[0-9]', password):
            raise ValidationError(self.get_help_text(), code=self.code)

    def get_help_text(self):
        return _('Password must contain at least one number.')


class SpecialCharacterValidator:
    code = 'password_no_special'

    def validate(self, password, user=None):
        if not any(character in SPECIAL_CHARACTERS for character in password):
            raise ValidationError(self.get_help_text(), code=self.code)

    def get_help_text(self):
        return _('Password must contain at least one special character.')


def educational_email_domain(email):
    domain = email.rsplit('@', 1)[-1].lower()
    allowed = [s.lower().lstrip('@.') for s in settings.ALLOWED_EMAIL_SUFFIXES]
    for suffix in allowed:
        if domain == suffix or domain.endswith('.' + suffix):
            return domain
    raise ValidationError(
        _('Not an educational address. Use your university email ending in %(suffix)s.'),
        code='email_not_educational',
        params={'suffix': allowed[0]},
    )
