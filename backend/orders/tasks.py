from celery import shared_task
from django.db import OperationalError
from django.utils import timezone

from .models import Order


@shared_task(
    autoretry_for=(OperationalError,), retry_backoff=True,
    retry_kwargs={'max_retries': 5},
)
def complete_due_orders():
    """Scan durable deadlines; settlement rechecks tickets under row locks."""
    eligible = Order.objects.filter(
        status=Order.Status.PAID, paid_at__isnull=False,
        completion_paused_at__isnull=True, completion_due_at__lte=timezone.now(),
    ).order_by('product_id', 'pk').values_list('pk', flat=True)
    count = 0
    for pk in eligible.iterator():
        count += bool(Order.objects.get(pk=pk).complete(automatic=True))
    return count
