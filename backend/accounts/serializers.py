from django.contrib.auth.password_validation import (
    validate_password as django_validate_password,
)
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from .models import Notification, Rating, User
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
    ticket = serializers.CharField()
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

    def validate_ticket(self, value):
        from django.core.cache import cache
        # Bind registration to the email verified by this ticket.
        email = cache.get(f'ticket_registration_{value}')
        if not email:
            raise serializers.ValidationError(
                'This session has expired. Start again.'
            )
        self.context['email'] = email
        return value

    def validate_password(self, value):
        email = self.context.get('email')
        # Give similarity validators the account details before the user exists.
        candidate = User(
            username=self.initial_data.get('username', '') or '',
            email=(email or '').strip().lower(),
            display_name=self.initial_data.get('display_name', '') or '',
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

        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        from django.core.cache import cache
        email = self.context['email']
        
        validated_data.pop('confirm_password')
        ticket = validated_data.pop('ticket')
        password = validated_data.pop('password')
        
        user = User(email=email, **validated_data)
        user.set_password(password)
        user.save()
        
        # Consume the registration ticket after the account has been saved.
        cache.delete(f'ticket_registration_{ticket}')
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
    totp = serializers.CharField(required=False, allow_blank=True, max_length=16, default='')
    totp_code = serializers.CharField(required=False, allow_blank=True, max_length=16, default='')


class SendOtpSerializer(serializers.Serializer):
    email = serializers.EmailField()
    purpose = serializers.ChoiceField(choices=['registration', 'password_reset'])

    def validate_email(self, value):
        value = value.strip().lower()
        try:
            educational_email_domain(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        return value

    def validate(self, attrs):
        return attrs


class VerifyOtpSerializer(serializers.Serializer):
    email = serializers.EmailField()
    purpose = serializers.ChoiceField(choices=['registration', 'password_reset'])
    code = serializers.RegexField(
        r'^[0-9]{6}$',
        error_messages={'invalid': 'Enter the 6-digit code from the email.'},
    )

    def validate(self, attrs):
        email = attrs.get('email')
        purpose = attrs.get('purpose')
        code = attrs.get('code')
        if not email or not purpose or not code:
            return attrs

        from django.core.cache import cache
        from django.conf import settings
        from django.contrib.auth.hashers import check_password
        
        record = cache.get(f'otp_{purpose}_{email}')
        if not record:
            raise serializers.ValidationError({'code': ['The code is incorrect or has expired.']})
            
        # Exhausting the attempt budget forces a new code to be requested.
        if not check_password(code, record['code']):
            record['attempts'] += 1
            left = max(settings.PASSWORD_RESET_MAX_ATTEMPTS - record['attempts'], 0)
            if left == 0:
                cache.delete(f'otp_{purpose}_{email}')
            else:
                cache.set(f'otp_{purpose}_{email}', record, timeout=settings.PASSWORD_RESET_CODE_TTL_MINUTES * 60)
                
            detail = 'The code is incorrect.'
            if left:
                detail = f'{detail} {left} {"try" if left == 1 else "tries"} left.'
            else:
                detail = 'Too many incorrect codes. Request a new one.'
            raise serializers.ValidationError({'code': [detail]})
            
        return attrs


class PasswordResetConfirmSerializer(serializers.Serializer):
    ticket = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(
        write_only=True, trim_whitespace=False, allow_blank=True
    )

    def validate_ticket(self, value):
        from django.core.cache import cache
        email = cache.get(f'ticket_password_reset_{value}')
        if not email:
            raise serializers.ValidationError(
                'This reset session has expired. Start again.'
            )
        self.context['email'] = email
        return value

    def validate_password(self, value):
        email = self.context.get('email')
        candidate = User.objects.filter(email=email).first() if email else None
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
    mfa_enabled = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'display_name', 'stripe_account_id', 'balance', 'can_trade', 'is_staff', 'mfa_enabled',
        ]
        read_only_fields = ['id', 'username', 'email', 'balance', 'can_trade', 'is_staff', 'mfa_enabled']

    def get_mfa_enabled(self, obj) -> bool:
        device = getattr(obj, 'totp_device', None)
        return device is not None and device.is_confirmed


class PublicUserSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)


class RaterSerializer(PublicUserSerializer):
    pass


class ReviewSerializer(serializers.ModelSerializer):
    rater = RaterSerializer(read_only=True)

    class Meta:
        model = Rating
        fields = ['id', 'score', 'comment', 'created_at', 'rater']


class ProfileUpdateSerializer(serializers.Serializer):
    display_name = serializers.CharField(max_length=60, allow_blank=True, required=False)
    stripe_account_id = serializers.CharField(max_length=100, allow_blank=True, required=False)

    def validate_display_name(self, value):
        return value.strip()


class NotificationSerializer(serializers.ModelSerializer):
    is_read = serializers.BooleanField(read_only=True)
    product_id = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ['id', 'kind', 'title', 'body', 'product_id', 'is_read', 'created_at']

    def get_product_id(self, obj):
        if obj.product_id is None or obj.product.is_deleted:
            return None
        return obj.product_id
