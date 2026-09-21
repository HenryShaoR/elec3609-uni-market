from django.core.management.base import BaseCommand

from orders.models import Order


class Command(BaseCommand):
    help = 'Release reservations whose payment window has closed.'

    def handle(self, *args, **options):
        released = Order.objects.release_expired()
        self.stdout.write(f'Released {released} expired reservation(s).')
