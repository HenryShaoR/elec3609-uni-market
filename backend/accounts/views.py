import threading
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import (
    CommonPasswordValidator,
    UserAttributeSimilarityValidator,
    get_default_password_validators,
)
from django.core.cache import cache
from django.utils import timezone
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from catalog.models import Product

from .emails import send_password_reset_code, send_verification_code
from .models import Notification, Rating, User, generate_code, generate_token
from core.permissions import IsNotStaff
from core.websockets import send_badge_update
from . import throttling
from .serializers import (
    LoginSerializer,
    NotificationSerializer,
    ProfileUpdateSerializer,
    ReviewSerializer,
    PasswordResetConfirmSerializer,
    SendOtpSerializer,
    VerifyOtpSerializer,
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

        # Require the confirmed second factor before creating the login session.
        device = getattr(user, 'totp_device', None)
        has_totp = device is not None and device.is_confirmed
        if has_totp:
            totp = (serializer.validated_data.get('totp') or serializer.validated_data.get('totp_code') or '').strip()
            if not totp:
                return Response(
                    {
                        'mfa_enabled': True,
                        'detail': 'Two-factor authentication code required.',
                    },
                    status=status.HTTP_200_OK,
                )
            success, message = device.verify_token(totp)
            if not success:
                return Response(
                    {
                        'detail': message,
                        'reason': 'invalid_totp',
                        'fields': {'totp': [message]},
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        throttling.clear(identifier, request)
        login(request, user)
        return Response({
            'user': UserSerializer(user).data,
            'mfa_enabled': has_totp,
        })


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

class SendOtpView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'resend'

    def post(self, request):
        serializer = SendOtpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']
        purpose = serializer.validated_data['purpose']

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        email_exists_any_status = User.objects.filter(email__iexact=email).exists()

        
        def background_otp_work():
            # Keep the public response generic while suppressing ineligible sends.
            if purpose == 'password_reset' and user is None:
                return
            if purpose == 'registration' and email_exists_any_status:
                return

            from django.contrib.auth.hashers import make_password
            code = generate_code()
            # Cache only the code's hash, scoped to its email and purpose.
            cache.set(
                f'otp_{purpose}_{email}',
                {'code': make_password(code), 'attempts': 0},
                timeout=settings.PASSWORD_RESET_CODE_TTL_MINUTES * 60
            )

            if purpose == 'password_reset':
                send_password_reset_code(user, code)
            else:
                send_verification_code(email, code)
                
        # Run asynchronously
        threading.Thread(target=background_otp_work).start()

        return Response(
            {'detail': 'If that address has an account, a 6-digit code is on its way.' if purpose == 'password_reset' else 'If that address is available, a 6-digit code is on its way.',
             'expires_in_minutes': settings.PASSWORD_RESET_CODE_TTL_MINUTES},
            status=status.HTTP_200_OK
        )


class VerifyOtpView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'reset_verify'

    def post(self, request):
        serializer = VerifyOtpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']
        purpose = serializer.validated_data['purpose']

        # Exchange the verified code for a short-lived, purpose-specific ticket.
        cache.delete(f'otp_{purpose}_{email}')
        ticket = generate_token()
        cache.set(f'ticket_{purpose}_{ticket}', email, timeout=settings.PASSWORD_RESET_TICKET_TTL_MINUTES * 60)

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
        # The reset ticket cannot be reused after a successful password change.
        cache.delete(f'ticket_password_reset_{ticket}')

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
            entry = {'value': email, 'educational': True}
            try:
                educational_email_domain(email)
            except Exception:
                entry['educational'] = False
            body['email'] = entry

        return Response(body)


class PasswordPolicyView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'min_length': settings.PASSWORD_MIN_LENGTH,
            'guidance': [
                validator.get_help_text()
                for validator in get_default_password_validators()
                if isinstance(validator, (CommonPasswordValidator, UserAttributeSimilarityValidator))
            ],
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
        if 'stripe_account_id' in payload.validated_data:
            user.stripe_account_id = payload.validated_data['stripe_account_id']
            user.save(update_fields=['stripe_account_id'])
        return Response(self.payload(user))

    @staticmethod
    def payload(user):
        rating = user.rating_summary
        device = getattr(user, 'totp_device', None)
        mfa_enabled = device is not None and device.is_confirmed
        return {
            'user': UserSerializer(user).data,
            'date_joined': user.date_joined,
            'rating_average': rating['average'],
            'rating_count': rating['count'],
            'sold_count': user.sold_count,
            'listing_count': user.listings.count(),
            'mfa_enabled': mfa_enabled,
        }


class PublicProfileView(APIView):
    permission_classes = [IsNotStaff]

    def get(self, request, username):
        if '\x00' in username:
            return Response(
                {'detail': 'No such member.'}, status=status.HTTP_404_NOT_FOUND
            )
        user = User.objects.filter(username__iexact=username, is_active=True).first()
        if user is None:
            return Response(
                {'detail': 'No such member.'}, status=status.HTTP_404_NOT_FOUND
            )

        rating = user.rating_summary
        reviews = (
            Rating.objects.filter(subject=user)
            .select_related('rater')
            .order_by('-created_at')[:20]
        )
        return Response({
            'username': user.username,
            'display_name': user.display_name,
            'date_joined': user.date_joined,
            'rating_average': rating['average'],
            'rating_count': rating['count'],
            'sold_count': user.sold_count,
            'reviews': ReviewSerializer(reviews, many=True).data,
        })


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = Notification.objects.filter(user=request.user).select_related(
            'product'
        )[:50]
        return Response(NotificationSerializer(rows, many=True).data)

    def post(self, request):
        Notification.objects.filter(user=request.user, read_at__isnull=True).update(
            read_at=timezone.now()
        )
        send_badge_update(request.user.id)
        return Response({'detail': 'All notifications marked as read.'})


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        notification = (
            Notification.objects.filter(user=request.user, pk=pk)
            .select_related('product')
            .first()
        )
        if notification is None:
            return Response(
                {'detail': 'No such notification.'}, status=status.HTTP_404_NOT_FOUND
            )
        notification.mark_read()
        send_badge_update(request.user.id)
        return Response(NotificationSerializer(notification).data)


class NotificationUnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            'count': Notification.objects.filter(
                user=request.user, read_at__isnull=True
            ).count()
        })
