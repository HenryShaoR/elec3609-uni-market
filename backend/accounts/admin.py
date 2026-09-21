from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ['username', 'email', 'display_name', 'is_staff']
    list_filter = ['is_staff', 'is_active']
    fieldsets = DjangoUserAdmin.fieldsets + (
        ('UniMarket', {'fields': ('display_name',)}),
    )
