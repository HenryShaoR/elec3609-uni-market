from django.conf import settings
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .emails import send_verification_email
from .models import EmailVerificationToken, User
from .serializers import (
    RegisterSerializer,
    ResendVerificationSerializer,
    UserSerializer,
    VerifyEmailSerializer,
    suggest_username,
)
from .validators import educational_email_domain


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'register'

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, token = serializer.save()
        link = send_verification_email(user, token)

        body = {
            'user': UserSerializer(user).data,
            'detail': (
                f'Account created. A verification email has been sent to {user.email}. '
                f'Verify within {settings.EMAIL_VERIFICATION_TTL_HOURS} hours to activate '
                f'your account.'
            ),
        }
        if settings.DEBUG:
            body['debug_verification_link'] = link
        return Response(body, status=status.HTTP_201_CREATED)


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            token = EmailVerificationToken.objects.select_related('user').get(
                token=serializer.validated_data['token']
            )
        except EmailVerificationToken.DoesNotExist:
            return Response(
                {'detail': 'This verification link is not valid.', 'reason': 'invalid'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if token.user.is_email_verified:
            return Response(
                {'detail': 'This account is already verified. Log in to continue.',
                 'reason': 'already_verified',
                 'user': UserSerializer(token.user).data},
                status=status.HTTP_200_OK,
            )

        if not token.is_usable:
            reason = 'expired' if token.is_expired else 'used'
            return Response(
                {'detail': 'This verification link has expired. Request a new one.',
                 'reason': reason,
                 'email': token.user.email},
                status=status.HTTP_400_BAD_REQUEST,
            )

        token.consume()
        token.user.mark_email_verified()
        return Response(
            {'detail': 'Account verified. Log in to continue.',
             'user': UserSerializer(token.user).data},
            status=status.HTTP_200_OK,
        )


class ResendVerificationView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'resend'

    def post(self, request):
        serializer = ResendVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email'].strip().lower()

        body = {
            'detail': 'If that address has an unverified account, a new link is on its way.'
        }
        user = User.objects.filter(email__iexact=email, is_email_verified=False).first()
        if user is not None:
            token = EmailVerificationToken.issue_for(user)
            link = send_verification_email(user, token)
            if settings.DEBUG:
                body['debug_verification_link'] = link
        return Response(body, status=status.HTTP_200_OK)


class AvailabilityView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'availability'

    def get(self, request):
        body = {}

        username = request.query_params.get('username', '').strip()
        if username:
            taken = User.objects.filter(username__iexact=username).exists()
            body['username'] = {'value': username, 'available': not taken}
            if taken:
                body['username']['suggestion'] = suggest_username(username)

        email = request.query_params.get('email', '').strip().lower()
        if email:
            entry = {'value': email, 'available': True, 'educational': True}
            try:
                educational_email_domain(email)
            except Exception:
                entry['educational'] = False
                entry['available'] = False
            else:
                entry['available'] = not User.objects.filter(email__iexact=email).exists()
            body['email'] = entry

        return Response(body)


class PasswordPolicyView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'min_length': settings.PASSWORD_MIN_LENGTH,
            'allowed_email_suffixes': settings.ALLOWED_EMAIL_SUFFIXES,
            'rules': [
                {'code': 'length',
                 'label': f'at least {settings.PASSWORD_MIN_LENGTH} characters'},
                {'code': 'upper', 'label': 'at least one uppercase letter'},
                {'code': 'lower', 'label': 'at least one lowercase letter'},
                {'code': 'digit', 'label': 'at least one number'},
                {'code': 'special', 'label': 'at least one special character'},
            ],
        })
