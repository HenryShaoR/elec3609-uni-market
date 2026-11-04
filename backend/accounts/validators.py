import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from zxcvbn import zxcvbn

SPECIAL_CHARACTERS = r'!@#$%^&*()_+-=[]{};:\'",.<>/?\\|`~'
DEFAULT_USER_ATTRIBUTES = ('username', 'first_name', 'last_name', 'email', 'display_name')


class ZxcvbnPasswordValidator:
    def __init__(self, min_score=4, user_attributes=DEFAULT_USER_ATTRIBUTES):
        self.min_score = int(min_score)
        self.user_attributes = tuple(user_attributes)

    def _extract_user_inputs(self, user):
        if not user:
            return []
        inputs = []
        for attr in self.user_attributes:
            val = getattr(user, attr, None)
            if not val or not isinstance(val, str):
                continue
            inputs.append(val)
            parts = re.split(r'[@._\s-]+', val)
            inputs.extend([p for p in parts if len(p) >= 2])
        return list(dict.fromkeys(inputs))

    def validate(self, password, user=None):
        user_inputs = self._extract_user_inputs(user)
        result = zxcvbn(password, user_inputs=user_inputs)

        has_user_input_match = any(
            match.get('dictionary_name') == 'user_inputs'
            for match in result.get('sequence', [])
        )
        if has_user_input_match:
            raise ValidationError(
                _("This password is too similar to your personal information."),
                code='password_too_similar',
            )

        if result['score'] < self.min_score:
            warning = result.get('feedback', {}).get('warning')
            suggestions = result.get('feedback', {}).get('suggestions', [])
            details = f"{warning} {' '.join(suggestions)}".strip()
            if details:
                message = f"This password is too common. {details}"
            else:
                message = _("This password is too common or easy to guess.")
            raise ValidationError(message, code='password_too_common')

    def get_help_text(self):
        return _(
            "Your password can't be a commonly used password or too similar to your other personal information."
        )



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
    if re.search(r'\.edu(?:\.[a-z]{2})?$', domain):
        return domain
    raise ValidationError(
        _('Not an educational address. Use your university email with .edu top level domain.'),
        code='email_not_educational',
    )
