from django.contrib import admin

from .models import Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ['id', 'reason', 'status', 'reporter', 'product', 'created_at']
    list_filter = ['status', 'reason']
    search_fields = ['reporter__username', 'product__title', 'detail']
    readonly_fields = [
        'reporter', 'product', 'order', 'reason', 'detail', 'created_at',
    ]
