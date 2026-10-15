from django.contrib.auth import login
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import UserSerializer
from .models import TOTPDevice
from .serializers import (
    GenerateTotpSerializer,
    TOTPDeviceSerializer,
    VerifyTotpSerializer,
)


class GenerateTotpView(APIView):
    """
    (Re-)generate a TOTP secret and token.
    Can be called with user_id in the request body (e.g. during onboarding or unauthenticated setup)
    or by an authenticated user.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = GenerateTotpSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['resolved_user']

        device = TOTPDevice.create_or_regenerate(user)
        payload = TOTPDeviceSerializer(device).data
        payload['detail'] = 'TOTP token and secret generated successfully.'
        return Response(payload, status=status.HTTP_200_OK)


class VerifyTotpView(APIView):
    """
    Verify a TOTP token as 2FA.
    Supports verifying before a session is created (user_id provided in request body)
    or for an already-authenticated user. Upon successful verification, logs the user in
    and creates a session.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = VerifyTotpSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['resolved_user']

        device = getattr(user, 'totp_device', None)
        if device is None:
            return Response(
                {
                    'detail': 'TOTP 2FA is not set up for this user.',
                    'verified': False,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        token = serializer.validated_data['token']
        success, message = device.verify_token(token)
        if not success:
            return Response(
                {
                    'detail': message,
                    'verified': False,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Successfully verified 2FA: create authenticated session
        login(request, user)

        return Response(
            {
                'detail': '2FA verification successful.',
                'verified': True,
                'user': UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class TotpStatusView(APIView):
    """
    Check TOTP status for a user (whether TOTP is enabled and confirmed).
    """
    permission_classes = [AllowAny]

    def get(self, request):
        user_id = request.query_params.get('user_id')
        user = None
        if user_id:
            from django.contrib.auth import get_user_model
            User = get_user_model()
            user = User.objects.filter(pk=user_id, is_active=True).first()
        elif request.user and request.user.is_authenticated:
            user = request.user

        if user is None:
            return Response(
                {'detail': 'User not found or unauthenticated.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        device = getattr(user, 'totp_device', None)
        has_device = device is not None
        is_confirmed = device.is_confirmed if has_device else False

        return Response({
            'user_id': user.id,
            'has_totp': has_device,
            'is_confirmed': is_confirmed,
            'last_used_at': device.last_used_at if has_device else None,
        })


class DisableTotpView(APIView):
    """
    Disable TOTP for a user.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        device = getattr(request.user, 'totp_device', None)
        if device is not None:
            device.delete()
            return Response({'detail': 'TOTP 2FA has been disabled.'})
        return Response({'detail': 'TOTP 2FA was not enabled.'})
