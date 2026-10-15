from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import serializers

from .models import TOTPDevice

User = get_user_model()


class GenerateTotpSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(required=False)
    identifier = serializers.CharField(required=False, allow_blank=True, max_length=150)

    def validate(self, attrs):
        user_id = attrs.get('user_id')
        identifier = attrs.get('identifier')
        request = self.context.get('request')

        user = None
        if user_id is not None:
            user = User.objects.filter(pk=user_id, is_active=True).first()
            if not user:
                raise serializers.ValidationError({'user_id': ['No active user found with this ID.']})
        elif identifier:
            user = User.objects.filter(
                Q(username__iexact=identifier) | Q(email__iexact=identifier),
                is_active=True,
            ).first()
            if not user:
                raise serializers.ValidationError({'identifier': ['No active user found with this username or email.']})
        elif request and request.user and request.user.is_authenticated:
            user = request.user
        else:
            raise serializers.ValidationError({
                'user_id': ['user_id is required when no authenticated session exists.']
            })

        attrs['resolved_user'] = user
        return attrs


class VerifyTotpSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(required=False)
    identifier = serializers.CharField(required=False, allow_blank=True, max_length=150)
    token = serializers.CharField(
        min_length=6,
        max_length=16,
        trim_whitespace=True,
        error_messages={'blank': 'TOTP token is required.'},
    )

    def validate_token(self, value):
        cleaned = value.replace(' ', '').replace('-', '')
        if not cleaned.isdigit():
            raise serializers.ValidationError('TOTP token must contain only digits.')
        if len(cleaned) != 6:
            raise serializers.ValidationError('TOTP token must be 6 digits.')
        return cleaned

    def validate(self, attrs):
        user_id = attrs.get('user_id')
        identifier = attrs.get('identifier')
        request = self.context.get('request')

        user = None
        if user_id is not None:
            user = User.objects.filter(pk=user_id, is_active=True).first()
            if not user:
                raise serializers.ValidationError({'user_id': ['No active user found with this ID.']})
        elif identifier:
            user = User.objects.filter(
                Q(username__iexact=identifier) | Q(email__iexact=identifier),
                is_active=True,
            ).first()
            if not user:
                raise serializers.ValidationError({'identifier': ['No active user found with this username or email.']})
        elif request and request.user and request.user.is_authenticated:
            user = request.user
        else:
            raise serializers.ValidationError({
                'user_id': ['user_id is required when verifying before a session is created.']
            })

        attrs['resolved_user'] = user
        return attrs


class TOTPDeviceSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(source='user.id', read_only=True)
    token = serializers.SerializerMethodField()
    otpauth_url = serializers.SerializerMethodField()

    class Meta:
        model = TOTPDevice
        fields = [
            'user_id',
            'secret',
            'token',
            'otpauth_url',
            'is_confirmed',
            'created_at',
            'updated_at',
            'last_used_at',
        ]
        read_only_fields = fields

    def get_token(self, obj) -> str:
        return obj.generate_token()

    def get_otpauth_url(self, obj) -> str:
        return obj.get_otpauth_url()
