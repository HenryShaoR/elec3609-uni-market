from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import Notification, User
from catalog.models import Category, Product
from .models import Order


@override_settings(ORDER_MAX_OPEN_PER_USER=10)
class ExpireOrdersCommandTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seller = User.objects.create_user(
            username='expiry_seller', email='expiry_seller@sydney.edu.au',
        )
        cls.buyer = User.objects.create_user(
            username='expiry_buyer', email='expiry_buyer@sydney.edu.au',
        )
        cls.category = Category.objects.get_or_create(name='Expiry books')[0]

    def reserve(self, title):
        product = Product.objects.create(
            seller=self.seller, category=self.category, title=title,
            description='A used textbook', price=Decimal('25.00'),
            condition='good', allows_pickup=True, allows_delivery=False,
        )
        return Order.place(self.buyer, product.pk)

    def run_command(self):
        output = StringIO()
        call_command('expire_orders', stdout=output)
        return output.getvalue().strip()

    def test_empty_database_reports_zero_releases(self):
        self.assertEqual(self.run_command(), 'Released 0 expired reservation(s).')
        self.assertFalse(Notification.objects.exists())

    def test_exact_deadline_releases_reservation_and_notifies_both_parties(self):
        order = self.reserve('Deadline textbook')
        now = timezone.now()
        Order.objects.filter(pk=order.pk).update(expires_at=now)

        with patch('orders.models.timezone.now', return_value=now):
            self.assertEqual(self.run_command(), 'Released 1 expired reservation(s).')

        order.refresh_from_db()
        order.product.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXPIRED)
        self.assertEqual(order.closed_at, now)
        self.assertEqual(order.product.status, Product.Status.AVAILABLE)
        notifications = Notification.objects.filter(kind=Notification.Kind.ORDER_EXPIRED)
        self.assertCountEqual(
            notifications.values_list('user_id', flat=True), [self.buyer.pk, self.seller.pk],
        )
        for notification in notifications:
            self.assertEqual(notification.product_id, order.product_id)
            self.assertIn(order.number, notification.title)

    def test_sweep_expires_only_overdue_pending_orders(self):
        overdue = [self.reserve('Overdue first'), self.reserve('Overdue second')]
        live = self.reserve('Still available for payment')
        paid = self.reserve('Already paid')
        paid.mark_paid()
        cancelled = self.reserve('Already cancelled')
        cancelled.cancel(self.buyer)
        now = timezone.now()
        Order.objects.filter(pk__in=[o.pk for o in [*overdue, paid, cancelled]]).update(
            expires_at=now - timedelta(seconds=1),
        )
        Order.objects.filter(pk=live.pk).update(expires_at=now + timedelta(seconds=1))

        with patch('orders.models.timezone.now', return_value=now):
            self.assertEqual(self.run_command(), 'Released 2 expired reservation(s).')

        for order, status, product_status in [
            *[(o, Order.Status.EXPIRED, Product.Status.AVAILABLE) for o in overdue],
            (live, Order.Status.PENDING, Product.Status.RESERVED),
            (paid, Order.Status.PAID, Product.Status.SOLD),
            (cancelled, Order.Status.CANCELLED, Product.Status.AVAILABLE),
        ]:
            with self.subTest(order=order.number):
                order.refresh_from_db()
                order.product.refresh_from_db()
                self.assertEqual(order.status, status)
                self.assertEqual(order.product.status, product_status)
        expired_notes = Notification.objects.filter(kind=Notification.Kind.ORDER_EXPIRED)
        self.assertEqual(expired_notes.count(), 4)
        self.assertEqual(
            set(expired_notes.values_list('product_id', flat=True)),
            {order.product_id for order in overdue},
        )

    def test_repeated_command_does_not_duplicate_notifications_or_change_closed_time(self):
        order = self.reserve('Repeated sweep')
        Order.objects.filter(pk=order.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        self.assertEqual(self.run_command(), 'Released 1 expired reservation(s).')
        order.refresh_from_db()
        closed_at = order.closed_at
        self.assertEqual(self.run_command(), 'Released 0 expired reservation(s).')
        order.refresh_from_db()
        self.assertEqual(order.closed_at, closed_at)
        self.assertEqual(order.status, Order.Status.EXPIRED)
        self.assertEqual(
            Notification.objects.filter(kind=Notification.Kind.ORDER_EXPIRED).count(), 2,
        )
