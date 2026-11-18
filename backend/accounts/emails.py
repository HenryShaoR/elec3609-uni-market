import json
import os
import urllib.request
from abc import ABC, abstractmethod

from django.conf import settings
from django.core.mail import send_mail


class EmailProvider(ABC):
    @abstractmethod
    def send(self, to_email: str, subject: str, body: str) -> None:
        pass


class ResendEmailProvider(EmailProvider):
    """Send transactional email via the Resend HTTPS API."""

    def __init__(
        self,
        api_key: str | None = None,
        from_email: str | None = None,
        api_url: str = 'https://api.resend.com/emails',
    ):
        self.api_key = api_key
        self.from_email = from_email
        self.api_url = api_url

    def send(self, to_email: str, subject: str, body: str) -> None:
        if getattr(settings, 'EMAIL_BACKEND', '') == 'django.core.mail.backends.locmem.EmailBackend':
            send_mail(subject, body, None, [to_email])
            return

        api_key = self.api_key or os.environ.get('RESEND_API_KEY', '')
        if not api_key:
            raise RuntimeError('Missing required environment variable: RESEND_API_KEY')

        from_email = (
            self.from_email
            or os.environ.get('RESEND_FROM_EMAIL')
            or getattr(settings, 'DEFAULT_FROM_EMAIL', 'UniMarket <onboarding@resend.dev>')
        )
        payload = json.dumps({
            'from': from_email,
            'to': [to_email],
            'subject': subject,
            'text': body,
        }).encode('utf-8')

        req = urllib.request.Request(
            self.api_url,
            data=payload,
            headers={
                'Authorization': f'Bearer {api_key}',
                'Content-Type': 'application/json',
                'User-Agent': 'UniTrade/1.0',
            },
            method='POST',
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status >= 400:
                raise RuntimeError(f'Resend API returned HTTP {resp.status}')


class GmailEmailProvider(EmailProvider):
    """Send transactional email via Django's configured SMTP (Gmail) backend."""

    def send(self, to_email: str, subject: str, body: str) -> None:
        send_mail(subject, body, None, [to_email])


# One-line switch between ResendEmailProvider and GmailEmailProvider:
EMAIL_PROVIDER: EmailProvider = ResendEmailProvider()


def send_verification_code(email, code):
    minutes = 10
    subject = 'Verify your student account'
    body = (
        f'Your UniMarket email verification code is {code}\n\n'
        f'It expires in {minutes} minutes.\n\n'
        f'If you did not request this, ignore this email.\n'
    )
    EMAIL_PROVIDER.send(email, subject, body)
    return code


def send_password_reset_code(user, code):
    minutes = settings.PASSWORD_RESET_CODE_TTL_MINUTES
    subject = 'Your UniMarket password reset code'
    body = (
        f'Hi {user.display_name or user.username},\n\n'
        f'Your password reset code is {code}\n\n'
        f'It expires in {minutes} minutes and can only be used once.\n\n'
        f'If you did not ask to reset your UniMarket password, ignore this email — '
        f'nothing has changed.\n'
    )
    EMAIL_PROVIDER.send(user.email, subject, body)
    return code
