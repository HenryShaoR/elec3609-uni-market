from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.utils import timezone
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .emails import send_password_reset_code, send_verification_email
from catalog.models import Product

from .models import EmailVerificationToken, Notification, PasswordResetCode, Rating, User
from . import throttling
from .serializers import (
    LoginSerializer,
    NotificationSerializer,
    ProfileUpdateSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PasswordResetVerifySerializer,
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
        send_verification_email(user, token)

        body = {
            'user': UserSerializer(user).data,
            'detail': (
                f'Account created. A verification email has been sent to {user.email}. '
                f'Verify within {settings.EMAIL_VERIFICATION_TTL_HOURS} hours to activate '
                f'your account.'
            ),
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
            send_verification_email(user, token)
        return Response(body, status=status.HTTP_200_OK)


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
            _record, code = PasswordResetCode.issue_for(user)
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

        record = PasswordResetCode.objects.filter(user=user, used_at__isnull=True).first()
        if record is None or not record.is_usable:
            return rejection

        if not record.matches(code):
            record.record_attempt()
            left = max(settings.PASSWORD_RESET_MAX_ATTEMPTS - record.attempts, 0)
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

        return Response({
            'ticket': record.issue_ticket(),
            'expires_in_minutes': settings.PASSWORD_RESET_TICKET_TTL_MINUTES,
        })


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'reset_confirm'

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record = serializer.context['record']

        user = record.user
        user.set_password(serializer.validated_data['password'])
        user.save(update_fields=['password'])
        record.consume()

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


class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(self.payload(request.user))

    def patch(self, request):
        payload = ProfileUpdateSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        user = request.user
        if 'display_name' in payload.validated_data:
            user.display_name = payload.validated_data['display_name']
            user.save(update_fields=['display_name'])
        return Response(self.payload(user))

    @staticmethod
    def payload(user):
        rating = Rating.summary_for(user)
        listings = user.listings.all()
        return {
            'user': UserSerializer(user).data,
            'date_joined': user.date_joined,
            'rating_average': rating['average'],
            'rating_count': rating['count'],
            'sold_count': listings.filter(status=Product.Status.SOLD).count(),
            'listing_count': listings.count(),
        }


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = Notification.objects.filter(user=request.user)[:50]
        return Response(NotificationSerializer(rows, many=True).data)

    def post(self, request):
        Notification.objects.filter(user=request.user, read_at__isnull=True).update(
            read_at=timezone.now()
        )
        return Response({'detail': 'All notifications marked as read.'})


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        notification = Notification.objects.filter(user=request.user, pk=pk).first()
        if notification is None:
            return Response(
                {'detail': 'No such notification.'}, status=status.HTTP_404_NOT_FOUND
            )
        notification.mark_read()
        return Response(NotificationSerializer(notification).data)


class NotificationUnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            'count': Notification.objects.filter(
                user=request.user, read_at__isnull=True
            ).count()
        })
