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
        f'Confirm this address to activate trading on UniMarket.\n\n'
        f'{link}\n\n'
        f'The link expires in {hours} hours. Until you open it your account stays '
        f'unverified and cannot list or buy.\n\n'
        f'If you did not create a UniMarket account, ignore this email.\n'
    )
    send_mail(subject, body, None, [user.email])
    return link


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
    send_mail(subject, body, None, [user.email])
    return code
