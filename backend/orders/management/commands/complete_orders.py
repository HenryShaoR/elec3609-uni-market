from django.core.management.base import BaseCommand
from django.utils import timezone
from orders.models import Order


class Command(BaseCommand):
    help = 'Settle paid orders after 168 unpaused hours. Safe to repeat or run concurrently.'

    def handle(self, *args, **options):
        eligible = Order.objects.filter(
            status=Order.Status.PAID, paid_at__isnull=False,
            completion_paused_at__isnull=True, completion_due_at__lte=timezone.now(),
        ).values_list('pk', flat=True)
        count = 0
        for pk in eligible.iterator():
            order = Order.objects.get(pk=pk)
            count += bool(order.complete(automatic=True))
        self.stdout.write(f'Completed {count} orders.')
