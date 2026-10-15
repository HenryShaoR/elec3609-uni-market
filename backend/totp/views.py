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
    Verify a TOTP token as MFA.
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
                    'detail': 'TOTP MFA is not set up for this user.',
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

        # Successfully verified MFA: create authenticated session
        login(request, user)

        return Response(
            {
                'detail': 'MFA verification successful.',
                'verified': True,
                'user': UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class DisableTotpView(APIView):
    """
    Disable TOTP for a user.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        device = getattr(request.user, 'totp_device', None)
        if device is not None:
            device.delete()
            return Response({'detail': 'TOTP MFA has been disabled.'})
        return Response({'detail': 'TOTP MFA was not enabled.'})
