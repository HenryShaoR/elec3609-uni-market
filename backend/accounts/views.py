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

from .emails import send_password_reset_code
from .models import User, generate_token
from . import throttling
from .serializers import (
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PasswordResetVerifySerializer,
    RegisterSerializer,
    UserSerializer,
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
        user = serializer.save()

        body = {
            'user': UserSerializer(user).data,
            'detail': 'Account created. Log in to continue.',
        }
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


from django.core.cache import cache
from .emails import send_verification_code
from .models import generate_code
from .serializers import SendVerificationCodeSerializer

class SendVerificationCodeView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'resend'

    def post(self, request):
        serializer = SendVerificationCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']

        code = generate_code()
        cache.set(f'email_verification_{email}', code, timeout=10 * 60)
        send_verification_code(email, code)

        return Response(
            {'detail': 'If that address is available, a 6-digit code is on its way.'},
            status=status.HTTP_200_OK
        )


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'reset_request'

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email'].strip().lower()

        body = {
            'detail': 'If that address has an account, a 6-digit code is on its way.',
            'expires_in_minutes': settings.PASSWORD_RESET_CODE_TTL_MINUTES,
        }

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user is not None:
            from django.contrib.auth.hashers import make_password
            code = generate_code()
            cache.set(
                f'pwd_reset_code_{email}', 
                {'code': make_password(code), 'attempts': 0}, 
                timeout=settings.PASSWORD_RESET_CODE_TTL_MINUTES * 60
            )
            send_password_reset_code(user, code)
        return Response(body, status=status.HTTP_200_OK)


class PasswordResetVerifyView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'reset_verify'

    def post(self, request):
        serializer = PasswordResetVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email'].strip().lower()
        code = serializer.validated_data['code']

        rejection = Response(
            {'detail': 'That code is not valid or has expired.', 'reason': 'invalid_code'},
            status=status.HTTP_400_BAD_REQUEST,
        )

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user is None:
            return rejection

        record = cache.get(f'pwd_reset_code_{email}')
        if record is None:
            return rejection

        from django.contrib.auth.hashers import check_password
        if not check_password(code, record['code']):
            record['attempts'] += 1
            left = max(settings.PASSWORD_RESET_MAX_ATTEMPTS - record['attempts'], 0)
            
            if left == 0:
                cache.delete(f'pwd_reset_code_{email}')
            else:
                cache.set(f'pwd_reset_code_{email}', record, timeout=settings.PASSWORD_RESET_CODE_TTL_MINUTES * 60)
                
            detail = 'That code is not correct.'
            if left:
                detail = f'{detail} {left} {"try" if left == 1 else "tries"} left.'
            else:
                detail = 'Too many incorrect codes. Request a new one.'
            return Response(
                {'detail': detail,
                 'reason': 'invalid_code' if left else 'exhausted',
                 'attempts_remaining': left},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cache.delete(f'pwd_reset_code_{email}')
        ticket = generate_token()
        cache.set(f'pwd_reset_ticket_{ticket}', email, timeout=settings.PASSWORD_RESET_TICKET_TTL_MINUTES * 60)

        return Response({
            'ticket': ticket,
            'expires_in_minutes': settings.PASSWORD_RESET_TICKET_TTL_MINUTES,
        })


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'reset_confirm'

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.context['email']
        ticket = serializer.validated_data['ticket']

        user = User.objects.get(email=email)
        user.set_password(serializer.validated_data['password'])
        user.save(update_fields=['password'])
        cache.delete(f'pwd_reset_ticket_{ticket}')

        return Response({'detail': 'Password updated. Log in with your new password.'})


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
            'rules': [
                {'code': 'length',
                 'label': f'at least {settings.PASSWORD_MIN_LENGTH} characters'},
                {'code': 'upper', 'label': 'at least one uppercase letter'},
                {'code': 'lower', 'label': 'at least one lowercase letter'},
                {'code': 'digit', 'label': 'at least one number'},
                {'code': 'special', 'label': 'at least one special character'},
            ],
        })
