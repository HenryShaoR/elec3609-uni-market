from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .emails import send_verification_email
from .models import EmailVerificationToken, User
from . import throttling
from .serializers import (
    LoginSerializer,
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


@method_decorator(ensure_csrf_cookie, name='get')
class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({'detail': 'CSRF cookie set.'})


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data['identifier']
        password = serializer.validated_data['password']

        if throttling.is_locked(identifier, request):
            return Response(
                {'detail': 'Too many failed attempts. Try again later.',
                 'reason': 'locked',
                 'attempts_remaining': 0},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        match = User.objects.filter(
            Q(username__iexact=identifier) | Q(email__iexact=identifier)
        ).first()
        user = None
        if match is not None:
            user = authenticate(request, username=match.username, password=password)

        if user is None:
            left = throttling.record_failure(identifier, request)
            detail = 'Invalid email/username or password.'
            if left:
                detail = f'{detail} {left} {"attempt" if left == 1 else "attempts"} remaining.'
            else:
                detail = 'Too many failed attempts. Try again later.'
            return Response(
                {'detail': detail,
                 'reason': 'invalid_credentials' if left else 'locked',
                 'attempts_remaining': left},
                status=status.HTTP_400_BAD_REQUEST if left
                else status.HTTP_429_TOO_MANY_REQUESTS,
            )

        throttling.clear(identifier, request)
        login(request, user)
        return Response({'user': UserSerializer(user).data})


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        logout(request)
        return Response({'detail': 'Signed out.'})


class MeView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if request.user is None or not request.user.is_authenticated:
            return Response({'user': None}, status=status.HTTP_200_OK)
        return Response({'user': UserSerializer(request.user).data})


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
