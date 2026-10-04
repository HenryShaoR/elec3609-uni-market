from django.contrib import admin

from .models import Order


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['number', 'status', 'product', 'buyer', 'seller', 'created_at', 'expires_at']
    list_filter = ['status']
    search_fields = ['number', 'product__title', 'buyer__username', 'seller__username']
    readonly_fields = [field.name for field in Order._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
