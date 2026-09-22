from urllib.parse import urlencode

from django.conf import settings
from django.core.mail import send_mail


def send_verification_code(email, code):
    minutes = 10
    subject = 'Verify your student account'
    body = (
        f'Your UniMarket email verification code is {code}\n\n'
        f'It expires in {minutes} minutes.\n\n'
        f'If you did not request this, ignore this email.\n'
    )
    send_mail(subject, body, None, [email])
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
    send_mail(subject, body, None, [user.email])
    return code
