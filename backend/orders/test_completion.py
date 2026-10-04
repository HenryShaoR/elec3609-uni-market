from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import close_old_connections, connection, connections
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Notification, User
from catalog.models import Category, Product
from moderation.models import Report
from orders.models import Order, ReservationError
from payments.models import Transaction


class CompletionFixture:
    def setUp(self):
        self.seller = User.objects.create_user(username='seller', email='seller@sydney.edu.au')
        self.buyer = User.objects.create_user(username='buyer', email='buyer@sydney.edu.au')
        self.category = Category.objects.get_or_create(name='Furniture')[0]
        self.product = Product.objects.create(
            seller=self.seller, category=self.category, title='Desk',
            description='Desk', price=Decimal('50.00'), condition='good',
            allows_delivery=False,
        )
        self.order = Order.place(self.buyer, self.product.pk)
        self.start = timezone.now()

    def at(self, hours):
        return patch('django.utils.timezone.now', return_value=self.start + timedelta(hours=hours))

    def pay(self):
        with self.at(0):
            self.order.mark_paid()

    def ticket(self, **kwargs):
        return Report.objects.create(
            reporter=self.buyer, product=self.product, order=self.order,
            reason='scam', **kwargs,
        )

    def assert_settled_once(self):
        self.order.refresh_from_db()
        self.seller.refresh_from_db()
        self.assertEqual(self.order.status, 'completed')
        self.assertEqual(self.seller.balance, self.order.total)
        self.assertEqual(Transaction.objects.filter(order=self.order).count(), 1)
        self.assertEqual(Notification.objects.filter(title='Order completed', user=self.seller).count(), 1)


class CompletionTests(CompletionFixture, TestCase):
    def test_payment_starts_timer_and_boundary_and_worker_idempotence(self):
        self.assertIsNone(self.order.paid_at)
        self.assertIsNone(self.order.completion_due_at)
        self.assertFalse(self.order.complete(automatic=True))
        self.pay()
        self.assertEqual(self.order.paid_at, self.start)
        self.assertEqual(self.order.completion_due_at, self.start + timedelta(hours=168))
        with self.at(167.999):
            call_command('complete_orders')
            self.order.refresh_from_db()
            self.assertEqual(self.order.status, 'paid')
        with self.at(168):
            call_command('complete_orders')
            call_command('complete_orders')
            self.order.complete(self.buyer)
        self.assert_settled_once()

    def test_pause_example_and_both_completion_paths_blocked(self):
        self.pay()
        with self.at(48):
            ticket = self.ticket()
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'under_review')
        self.assertEqual(self.order.completion_remaining, timedelta(hours=120))
        self.assertIsNone(self.order.completion_due_at)
        with self.at(120):
            self.assertFalse(self.order.complete(automatic=True))
            with self.assertRaises(ReservationError):
                self.order.complete(self.buyer)
            ticket.resolve('dismissed')
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'paid')
        self.assertEqual(self.order.completion_due_at, self.start + timedelta(hours=240))
        self.assertFalse(Transaction.objects.exists())
        with self.at(239):
            self.assertFalse(self.order.complete(automatic=True))
        with self.at(240):
            self.assertTrue(self.order.complete(automatic=True))
        self.assert_settled_once()

    def test_overlap_repeated_pause_and_reopen(self):
        self.pay()
        with self.at(24):
            first = self.ticket()
        with self.at(48):
            second = self.ticket()
            first.resolve('upheld')
        self.order.refresh_from_db()
        self.assertEqual(self.order.completion_remaining, timedelta(hours=144))
        self.assertEqual(self.order.completion_paused_at, self.start + timedelta(hours=24))
        with self.at(72):
            second.resolve('dismissed')
        self.order.refresh_from_db()
        self.assertEqual(self.order.completion_due_at, self.start + timedelta(hours=216))
        with self.at(96):
            first.resolve('reviewing')
        with self.at(120):
            first.resolve('dismissed')
        self.order.refresh_from_db()
        self.assertEqual(self.order.completion_due_at, self.start + timedelta(hours=240))
        self.assertFalse(Transaction.objects.exists())

    def test_ticket_open_before_payment(self):
        ticket = self.ticket()
        self.assertEqual(Order.objects.get(pk=self.order.pk).status, 'pending')
        self.pay()
        self.assertEqual(self.order.status, 'under_review')
        self.assertEqual(self.order.completion_remaining, timedelta(hours=168))
        with self.at(72):
            ticket.resolve('upheld')
        self.order.refresh_from_db()
        self.assertEqual(self.order.completion_due_at, self.start + timedelta(hours=240))
        self.assertEqual(self.order.status, 'paid')
        self.assertFalse(Transaction.objects.exists())

    def test_unrelated_report_does_not_pause(self):
        self.pay()
        Report.objects.create(reporter=self.buyer, product=self.product, reason='scam')
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'paid')
        with self.at(168):
            self.assertTrue(self.order.complete(automatic=True))

    def test_invalid_association_and_reassignment_rejected(self):
        stranger = User.objects.create_user(username='stranger')
        with self.assertRaises(ValidationError):
            Report.objects.create(reporter=stranger, product=self.product, order=self.order, reason='scam')
        ticket = self.ticket()
        ticket.order = None
        with self.assertRaises(ValidationError):
            ticket.save()

    def test_api_association_is_validated_and_explicit_listing_report_stays_unrelated(self):
        self.pay()
        self.client.force_login(self.buyer)
        url = reverse('moderation:report-list')
        response = self.client.post(url, {'product_id': self.product.pk, 'reason': 'scam', 'order_number': None}, content_type='application/json')
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()['order_number'])
        self.assertEqual(Order.objects.get(pk=self.order.pk).status, 'paid')
        response = self.client.post(url, {'product_id': self.product.pk, 'reason': 'scam', 'order_number': 'UM-NOTMINE'}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        response = self.client.post(url, {'product_id': self.product.pk, 'reason': 'scam'}, content_type='application/json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['order_number'], self.order.number)
        self.assertEqual(Order.objects.get(pk=self.order.pk).status, 'under_review')

    def test_bulk_status_updates_and_admin_save(self):
        self.pay()
        with self.at(24):
            first = self.ticket()
            second = self.ticket()
        with self.at(48):
            Report.objects.filter(pk__in=[first.pk, second.pk]).update(status='upheld', resolution_note='Batch')
        self.order.refresh_from_db()
        self.assertEqual(self.order.completion_due_at, self.start + timedelta(hours=192))
        with self.at(72):
            first.refresh_from_db()
            first.status = 'reviewing'
            admin.site._registry[Report].save_model(None, first, None, True)
        self.assertEqual(Order.objects.get(pk=self.order.pk).status, 'under_review')
        with self.at(96):
            first.status = 'dismissed'
            admin.site._registry[Report].save_model(None, first, None, True)
        self.order.refresh_from_db()
        self.assertEqual(self.order.completion_due_at, self.start + timedelta(hours=216))
        self.assertFalse(Transaction.objects.exists())

    def test_individual_and_batch_moderation_api_preserve_outcomes(self):
        self.pay()
        moderator = User.objects.create_user(username='moderator', is_staff=True)
        self.client.force_login(moderator)
        with self.at(24):
            first = self.ticket()
            second = self.ticket()
        with self.at(48):
            response = self.client.post(reverse('moderation:admin-report-resolve', args=[first.pk]), {'status': 'dismissed'}, content_type='application/json')
            self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.get(pk=self.order.pk).status, 'under_review')
        with self.at(72):
            third = self.ticket()
            response = self.client.post(reverse('moderation:admin-report-resolve', args=[second.pk]), {'status': 'upheld', 'take_down': True}, content_type='application/json')
            self.assertEqual(response.status_code, 200)
        third.refresh_from_db()
        self.product.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(third.status, 'upheld')
        self.assertEqual(self.order.status, 'paid')
        self.assertEqual(self.order.completion_due_at, self.start + timedelta(hours=216))
        self.assertEqual(self.product.status, 'sold')
        self.assertIsNotNone(self.product.high_risk_at)
        self.assertFalse(Transaction.objects.exists())

    def test_direct_listing_moderation_resumes_timer(self):
        self.pay()
        moderator = User.objects.create_user(username='moderator', is_staff=True)
        self.client.force_login(moderator)
        with self.at(24):
            self.ticket()
            self.ticket()
        with self.at(48):
            response = self.client.post(reverse('moderation:admin-listing-take-down', args=[self.product.pk]))
            self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'paid')
        self.assertEqual(self.order.completion_due_at, self.start + timedelta(hours=192))
        self.assertFalse(Transaction.objects.exists())

    def test_terminal_and_legacy_orders_never_automatically_settle(self):
        for status in ('pending', 'cancelled', 'expired', 'completed'):
            Order.objects.filter(pk=self.order.pk).update(status=status, paid_at=self.start, completion_due_at=self.start)
            self.assertFalse(self.order.complete(automatic=True))
        Order.objects.filter(pk=self.order.pk).update(status='paid', paid_at=None, completion_due_at=None)
        self.assertFalse(self.order.complete(automatic=True))
        self.order.complete(self.buyer)
        self.assert_settled_once()

    def test_failed_settlement_rolls_back_and_retry_succeeds(self):
        self.pay()
        with patch('payments.models.Transaction.objects.create', side_effect=RuntimeError('Database failure')):
            with self.assertRaises(RuntimeError):
                self.order.complete(self.buyer)
        self.order.refresh_from_db()
        self.seller.refresh_from_db()
        self.assertEqual(self.order.status, 'paid')
        self.assertEqual(self.seller.balance, Decimal('0'))
        self.assertFalse(Notification.objects.filter(title='Order completed').exists())
        self.order.complete(self.buyer)
        self.assert_settled_once()

    def test_stale_objects_payment_retry_and_manual_completion(self):
        stale = Order.objects.get(pk=self.order.pk)
        self.pay()
        with self.at(24):
            stale.mark_paid()
        self.assertEqual(stale.paid_at, self.start)
        self.assertEqual(Notification.objects.filter(kind='order_paid').count(), 1)
        self.order.complete(self.buyer)
        stale.complete(self.buyer)
        self.assert_settled_once()


class CompletionConcurrencyTests(CompletionFixture, TransactionTestCase):
    def concurrent(self, *actions):
        if connection.vendor != 'postgresql':
            self.skipTest('Real PostgreSQL row locks required')
        barrier = Barrier(len(actions))
        def run(action):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return action()
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=len(actions)) as pool:
            results = list(pool.map(run, actions))
        return results

    def test_manual_and_automatic_settle_once(self):
        self.pay()
        Order.objects.filter(pk=self.order.pk).update(completion_due_at=timezone.now() - timedelta(seconds=1))
        self.concurrent(
            lambda: Order.objects.get(pk=self.order.pk).complete(self.buyer),
            lambda: Order.objects.get(pk=self.order.pk).complete(automatic=True),
            lambda: Order.objects.get(pk=self.order.pk).complete(automatic=True),
        )
        self.assert_settled_once()

    def test_ticket_creation_races_completion(self):
        self.pay()
        Order.objects.filter(pk=self.order.pk).update(completion_due_at=timezone.now() - timedelta(seconds=1))
        self.concurrent(self.ticket, lambda: Order.objects.get(pk=self.order.pk).complete(automatic=True))
        self.order.refresh_from_db()
        if self.order.status == 'completed':
            self.assert_settled_once()  # Settlement held the lock before ticket creation.
        else:
            self.assertEqual(self.order.status, 'under_review')
            self.assertFalse(Transaction.objects.exists())

    def test_resolution_races_completion_and_worker_retry(self):
        self.pay()
        Order.objects.filter(pk=self.order.pk).update(completion_due_at=timezone.now() - timedelta(seconds=1))
        ticket = self.ticket()
        self.concurrent(
            lambda: Report.objects.get(pk=ticket.pk).resolve('dismissed'),
            lambda: Order.objects.get(pk=self.order.pk).complete(automatic=True),
        )
        call_command('complete_orders')
        self.assert_settled_once()

    def test_ticket_creation_races_payment(self):
        self.concurrent(
            self.ticket,
            lambda: Order.objects.get(pk=self.order.pk).mark_paid(),
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'under_review')
        self.assertIsNotNone(self.order.paid_at)
        self.assertIsNone(self.order.completion_due_at)
        self.assertLessEqual(self.order.completion_remaining, timedelta(hours=168))
        self.assertFalse(Transaction.objects.exists())

    def test_concurrent_payment_retries(self):
        self.concurrent(
            lambda: Order.objects.get(pk=self.order.pk).mark_paid(),
            lambda: Order.objects.get(pk=self.order.pk).mark_paid(),
        )
        self.order.refresh_from_db()
        self.assertIsNotNone(self.order.paid_at)
        self.assertEqual(Notification.objects.filter(kind='order_paid').count(), 1)
