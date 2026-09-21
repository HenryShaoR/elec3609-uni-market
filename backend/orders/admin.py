from django.contrib import admin

from .models import Order


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['number', 'status', 'product', 'buyer', 'seller', 'created_at', 'expires_at']
    list_filter = ['status']
    search_fields = ['number', 'product__title', 'buyer__username', 'seller__username']
    readonly_fields = ['number', 'created_at']
