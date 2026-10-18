import time
import uuid
from copy import deepcopy
from unittest.mock import patch

from celery.contrib.testing.worker import start_worker
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.db import transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from chat.consumers import NotificationConsumer
from core.celery import app
from payments.models import Transaction
from .models import Order
from .tasks import complete_due_orders
from .test_completion import CompletionFixture

IN_MEMORY_CHANNELS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}
REDIS_TEST_CHANNELS = deepcopy(settings.CHANNEL_LAYERS)
REDIS_TEST_CHANNELS['default']['CONFIG']['prefix'] = f'timer-test-{uuid.uuid4().hex}'


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class TimerTaskTests(CompletionFixture, TestCase):
    def test_task_waits_for_deadline_and_tickets_and_pays_once(self):
        self.pay()
        with self.at(24):
            self.assertEqual(complete_due_orders.run(), 0)
            ticket = self.ticket()
        with self.at(200):
            self.assertEqual(complete_due_orders.run(), 0)
            ticket.resolve('dismissed')
            self.assertEqual(complete_due_orders.run(), 0)
        with self.at(344):
            self.assertEqual(complete_due_orders.run(), 1)
            self.assertEqual(complete_due_orders.run(), 0)
        self.assert_settled_once()

    def login_admin(self):
        moderator = User.objects.create_user(username='timer_admin', is_staff=True)
        self.client.force_login(moderator)

    def resolve(self, ticket, **values):
        response = self.client.post(
            reverse('moderation:admin-report-resolve', args=[ticket.pk]),
            {'status': 'dismissed', **values}, content_type='application/json',
        )
        self.assertEqual(response.status_code, 200, response.content)

    def test_only_last_admin_resolution_completes_order_immediately(self):
        self.pay()
        first, second = self.ticket(), self.ticket()
        self.login_admin()
        self.resolve(first)
        self.assertEqual(Order.objects.get(pk=self.order.pk).status, 'under_review')
        self.assertFalse(Transaction.objects.exists())
        self.resolve(second)
        self.assert_settled_once()
        self.assertFalse(self.order.complete(after_review=True))
        self.assertEqual(complete_due_orders.run(), 0)
        self.assertIsNone(self.order.completion_due_at)
        self.assertIsNone(self.order.completion_paused_at)

    def test_partial_refund_does_not_pay_seller_twice_after_resolution(self):
        self.pay()
        ticket = self.ticket()
        self.login_admin()
        self.resolve(ticket, status='upheld', refund_amount='20.00')
        self.order.refresh_from_db()
        self.seller.refresh_from_db()
        self.buyer.refresh_from_db()
        self.assertEqual(self.order.status, 'completed')
        self.assertEqual(self.seller.balance, self.order.total - 20)
        self.assertEqual(self.buyer.balance, 20)
        self.assertFalse(self.order.complete(after_review=True))
        self.assertEqual(complete_due_orders.run(), 0)
        self.assertEqual(Transaction.objects.filter(type='earning').count(), 1)

    def test_full_refund_remains_refunded_after_resolution(self):
        self.pay()
        ticket = self.ticket()
        self.login_admin()
        self.resolve(ticket, status='upheld', refund_amount=str(self.order.total))
        self.order.refresh_from_db()
        self.seller.refresh_from_db()
        self.assertEqual(self.order.status, 'refunded')
        self.assertEqual(self.seller.balance, 0)
        self.assertFalse(self.order.complete(after_review=True))
        self.assertEqual(complete_due_orders.run(), 0)
        self.assertFalse(Transaction.objects.filter(type='earning').exists())

    @patch('orders.models.send_order_update')
    def test_pause_event_is_sent_only_after_commit(self, send):
        self.pay()
        with self.captureOnCommitCallbacks(execute=True):
            self.ticket()
            send.assert_not_called()
        send.assert_called_once_with(self.order.number, self.buyer.pk, self.seller.pk)
        self.assertEqual(Order.objects.get(pk=self.order.pk).status, 'under_review')

    @patch('orders.models.send_order_update')
    def test_rolled_back_ticket_sends_no_event_and_does_not_pause(self, send):
        self.pay()
        with self.captureOnCommitCallbacks(execute=True):
            with transaction.atomic():
                self.ticket()
                transaction.set_rollback(True)
        send.assert_not_called()
        self.assertEqual(Order.objects.get(pk=self.order.pk).status, 'paid')


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class RedisTimerIntegrationTests(CompletionFixture, TransactionTestCase):
    @override_settings(CHANNEL_LAYERS=REDIS_TEST_CHANNELS)
    async def test_committed_ticket_pause_reaches_both_parties_over_redis(self):
        await database_sync_to_async(self.pay)()
        clients = []
        try:
            for user in (self.buyer, self.seller):
                client = WebsocketCommunicator(NotificationConsumer.as_asgi(), '/ws/notifications/')
                client.scope['user'] = user
                clients.append(client)
                connected, _ = await client.connect()
                self.assertTrue(connected)
            await database_sync_to_async(self.ticket)()
            for client in clients:
                self.assertEqual(await client.receive_json_from(), {
                    'type': 'order_updated', 'order_number': self.order.number,
                })
            await database_sync_to_async(self.order.refresh_from_db)()
            self.assertEqual(self.order.status, 'under_review')
            self.assertIsNone(self.order.completion_due_at)
        finally:
            for client in clients:
                await client.disconnect()

    def test_redis_delivers_completion_to_celery_worker(self):
        self.pay()
        Order.objects.filter(pk=self.order.pk).update(completion_due_at=timezone.now())
        # A unique queue keeps the development worker away from the test database.
        queue = f'timer-test-{uuid.uuid4().hex}'
        with start_worker(app, perform_ping_check=False, pool='solo', queues=[queue]):
            complete_due_orders.apply_async(queue=queue)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                self.order.refresh_from_db()
                if self.order.status == 'completed':
                    break
                time.sleep(0.05)
            self.assert_settled_once()
