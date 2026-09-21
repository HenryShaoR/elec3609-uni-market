from django.contrib.auth.password_validation import (
    validate_password as django_validate_password,
)
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from .models import PasswordResetCode, User
from .validators import educational_email_domain


class RegisterSerializer(serializers.Serializer):
    username = serializers.RegexField(
        r'^[a-zA-Z0-9._-]+$',
        min_length=3,
        max_length=30,
        error_messages={
            'invalid': 'Use letters, numbers, dots, underscores and hyphens only.',
            'min_length': 'Username must be at least 3 characters.',
        },
    )
    email = serializers.EmailField()
    code = serializers.RegexField(
        r'^[0-9]{6}$',
        error_messages={'invalid': 'Enter the 6-digit code from the email.'},
    )
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(
        write_only=True, trim_whitespace=False, allow_blank=True
    )
    display_name = serializers.CharField(max_length=60, required=False, allow_blank=True)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError(
                f'Username already taken. Try {suggest_username(value)}.'
            )
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        try:
            educational_email_domain(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                'An account already exists for this address. Log in instead.'
            )
        return value

    def validate_password(self, value):
        candidate = User(
            username=self.initial_data.get('username', '') or '',
            email=(self.initial_data.get('email', '') or '').strip().lower(),
        )
        try:
            django_validate_password(value, user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def validate(self, attrs):
        errors = {}

        if not attrs.get('confirm_password'):
            errors['confirm_password'] = ['This field is required.']
        elif attrs.get('password') != attrs.get('confirm_password'):
            errors['confirm_password'] = ['Passwords do not match.']

        email = attrs.get('email')
        code = attrs.get('code')
        if email and code:
            from django.core.cache import cache
            cached_code = cache.get(f'email_verification_{email}')
            if cached_code != code:
                errors['code'] = ['The code is incorrect or has expired.']

        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        from django.core.cache import cache
        email = validated_data.get('email')
        
        validated_data.pop('confirm_password')
        validated_data.pop('code')
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        
        cache.delete(f'email_verification_{email}')
        return user


def suggest_username(taken):
    for suffix in range(1, 100):
        candidate = f'{taken}{suffix:02d}'
        if not User.objects.filter(username__iexact=candidate).exists():
            return candidate
    return f'{taken}_new'


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(trim_whitespace=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class SendVerificationCodeSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        value = value.strip().lower()
        try:
            educational_email_domain(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                'An account already exists for this address. Log in instead.'
            )
        return value


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetVerifySerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.RegexField(
        r'^[0-9]{6}$',
        error_messages={'invalid': 'Enter the 6-digit code from the email.'},
    )


class PasswordResetConfirmSerializer(serializers.Serializer):
    ticket = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(
        write_only=True, trim_whitespace=False, allow_blank=True
    )

    def validate_ticket(self, value):
        record = PasswordResetCode.objects.select_related('user').filter(ticket=value).first()
        if record is None or not record.ticket_is_usable:
            raise serializers.ValidationError(
                'This reset session has expired. Start again.'
            )
        self.context['record'] = record
        return value

    def validate_password(self, value):
        record = self.context.get('record')
        candidate = record.user if record is not None else None
        try:
            django_validate_password(value, user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def validate(self, attrs):
        if not attrs.get('confirm_password'):
            raise serializers.ValidationError(
                {'confirm_password': ['This field is required.']}
            )
        if attrs['password'] != attrs['confirm_password']:
            raise serializers.ValidationError(
                {'confirm_password': ['Passwords do not match.']}
            )
        return attrs


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'display_name', 'can_trade']
        read_only_fields = fields
