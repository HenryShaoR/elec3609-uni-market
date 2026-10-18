from django.core.management.base import BaseCommand
from orders.tasks import complete_due_orders


class Command(BaseCommand):
    help = 'Settle paid orders after 168 unpaused hours. Safe to repeat or run concurrently.'

    def handle(self, *args, **options):
        count = complete_due_orders()
        self.stdout.write(f'Completed {count} orders.')
