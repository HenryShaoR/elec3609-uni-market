from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import EmailVerificationToken, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ['username', 'email', 'display_name', 'is_email_verified', 'is_staff']
    list_filter = ['is_email_verified', 'is_staff', 'is_active']
    fieldsets = DjangoUserAdmin.fieldsets + (
        ('UniMarket', {'fields': ('display_name', 'is_email_verified', 'email_verified_at')}),
    )


@admin.register(EmailVerificationToken)
class EmailVerificationTokenAdmin(admin.ModelAdmin):
    list_display = ['user', 'created_at', 'expires_at', 'used_at']
    list_filter = ['used_at']
    search_fields = ['user__username', 'user__email']
