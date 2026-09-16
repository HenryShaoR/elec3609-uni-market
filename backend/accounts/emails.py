from urllib.parse import urlencode

from django.conf import settings
from django.core.mail import send_mail


def verification_link(token):
    return f'{settings.FRONTEND_URL}/verify-email?{urlencode({"token": token.token})}'


def send_verification_email(user, token):
    link = verification_link(token)
    hours = settings.EMAIL_VERIFICATION_TTL_HOURS
    subject = 'Verify your student account'
    body = (
        f'Hi {user.display_name or user.username},\n\n'
        f'Confirm this address to activate trading on Relay.\n\n'
        f'{link}\n\n'
        f'The link expires in {hours} hours. Until you open it your account stays '
        f'unverified and cannot list or buy.\n\n'
        f'If you did not create a Relay account, ignore this email.\n'
    )
    send_mail(subject, body, None, [user.email])
    return link
