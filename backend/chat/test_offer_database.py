"""Database regressions for offer permissions and reservation cleanup in chat."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.db import IntegrityError, close_old_connections, connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import Notification, User
from catalog.models import Category, Product
from orders.models import Order, ReservationError
from payments.models import Transaction
from .models import Conversation, Message, Offer
from .offers import create_offer


IN_MEMORY_CHANNELS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}
CHAT_READS = ('conversation-list', 'conversation-detail', 'message-list')


class OfferDatabaseFixture:
    def setUp(self):
        super().setUp()
        self.now = timezone.now()
        clock = patch('django.utils.timezone.now', return_value=self.now)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.seller, self.buyer, self.other_buyer, self.outsider = [
            User.objects.create_user(username=name, email=f'{name}@sydney.edu.au')
            for name in ('db_seller', 'db_buyer', 'db_other', 'db_outsider')
        ]
        self.category = Category.objects.create(name='Database offers')
        self.product = self.make_product()
        self.conversation = Conversation.objects.create(product=self.product, buyer=self.buyer)

    def make_product(self, **overrides):
        values = dict(
            seller=self.seller, category=self.category, title='Study desk',
            price=Decimal('100.00'), condition='good', allows_pickup=True,
            allows_delivery=True, delivery_fee=Decimal('10.00'),
        )
        values.update(overrides)
        return Product.objects.create(**values)

    def make_offer(self, conversation=None, price='60.00'):
        message, _ = create_offer(self.seller, (conversation or self.conversation).pk, {'price': price})
        return Offer.objects.get(pk=message['offer']['id'])

    def held_chat(self, product=None):
        """An older offer holds the listing; a newer buyer offer outlives it."""
        product = product or self.product
        old_chat = Conversation.objects.create(product=product, buyer=self.other_buyer)
        with patch('django.utils.timezone.now', return_value=self.now - timedelta(minutes=20)):
            older = self.make_offer(old_chat, price='50.00')
        chat, _ = Conversation.objects.get_or_create(product=product, buyer=self.buyer)
        newer = self.make_offer(chat)
        order = Order.place(self.other_buyer, product.pk, is_delivery=False, offer_id=older.pk)
        return chat, older, newer, order

    def chat_url(self, endpoint, chat=None):
        kwargs = None if endpoint == 'conversation-list' else {'pk': (chat or self.conversation).pk}
        return reverse(endpoint, kwargs=kwargs)

    def read_chat(self, endpoint, chat=None, user=None):
        client = APIClient()
        client.force_authenticate(user or self.buyer)
        return client.get(self.chat_url(endpoint, chat))

    def financial_state(self):
        return (
            list(User.objects.order_by('pk').values_list('pk', 'balance')),
            list(Transaction.objects.order_by('pk').values()),
        )

    def assert_expired_once(self, order):
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXPIRED)
        self.assertEqual(order.closed_at, order.expires_at)
        notifications = Notification.objects.filter(
            product_id=order.product_id, kind=Notification.Kind.ORDER_EXPIRED,
        )
        self.assertCountEqual(notifications.values_list('user_id', flat=True), [order.buyer_id, order.seller_id])


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class OfferDatabaseTests(OfferDatabaseFixture, TestCase):
    def test_normal_offer_persists_message_price_deadline_and_read_counts(self):
        Message.objects.create(conversation=self.conversation, sender=self.buyer, text='Can you do less?')
        finances = self.financial_state()
        offer = self.make_offer(price='42.50')
        message = Message.objects.get(pk=offer.message_id)
        self.conversation.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual((message.sender_id, message.conversation_id, message.type), (
            self.seller.pk, self.conversation.pk, Message.Type.OFFER,
        ))
        self.assertEqual((offer.price, offer.original_price), (Decimal('42.50'), Decimal('100.00')))
        self.assertEqual(offer.expires_at, self.now + timedelta(minutes=30))
        self.assertIsNone(offer.order_id)
        self.assertEqual(self.conversation.seller_read_count, 2)
        self.assertEqual(self.conversation.buyer_read_count, 0)
        self.assertEqual((self.product.status, self.product.price), ('available', Decimal('100.00')))
        self.assertFalse(Order.objects.exists())
        self.assertFalse(Notification.objects.exists())
        self.assertEqual(self.financial_state(), finances)

    def test_restored_permissions_use_database_instead_of_stale_user(self):
        for flags in ({'is_active': False}, {'is_staff': True}):
            with self.subTest(flags=flags):
                User.objects.filter(pk=self.seller.pk).update(**flags)
                stale_user = User.objects.get(pk=self.seller.pk)
                User.objects.filter(pk=self.seller.pk).update(is_active=True, is_staff=False)
                message, recipient = create_offer(stale_user, self.conversation.pk, {'price': '40.00'})
                self.assertEqual(recipient, self.buyer.pk)
                self.assertTrue(Offer.objects.filter(pk=message['offer']['id'], message__sender=self.seller).exists())

    def test_denied_sellers_cannot_write_or_expire_an_existing_hold(self):
        _, _, _, order = self.held_chat()
        self.clock.return_value = order.expires_at
        counts = (Message.objects.count(), Offer.objects.count(), Notification.objects.count())
        finances = self.financial_state()
        for flags in ({'is_active': False}, {'is_active': True, 'is_staff': True}):
            with self.subTest(flags=flags):
                User.objects.filter(pk=self.seller.pk).update(**flags)
                with self.assertRaises(ValidationError):
                    create_offer(self.seller, self.conversation.pk, {'price': '40.00'})
                order.refresh_from_db()
                self.product.refresh_from_db()
                self.assertEqual(order.status, Order.Status.PENDING)
                self.assertEqual(self.product.status, Product.Status.RESERVED)
                self.assertEqual((Message.objects.count(), Offer.objects.count(), Notification.objects.count()), counts)
                self.assertEqual(self.financial_state(), finances)

    def test_database_listing_price_is_used_after_an_edit(self):
        Product.objects.filter(pk=self.product.pk).update(price=Decimal('40.00'))
        with self.assertRaises(ValidationError):
            self.make_offer(price='50.00')
        self.assertFalse(Message.objects.exists())
        self.assertFalse(Offer.objects.exists())
        offer = self.make_offer(price='35.00')
        self.assertEqual(offer.original_price, Decimal('40.00'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.price, Decimal('40.00'))

    def test_chat_reads_preserve_live_holds_one_microsecond_before_expiry(self):
        for endpoint in CHAT_READS:
            with self.subTest(endpoint=endpoint):
                self.clock.return_value = self.now
                product = self.make_product()
                chat, _, newer, order = self.held_chat(product)
                self.clock.return_value = order.expires_at - timedelta(microseconds=1)
                response = self.read_chat(endpoint, chat)
                self.assertEqual(response.status_code, 200)
                order.refresh_from_db()
                product.refresh_from_db()
                newer.refresh_from_db()
                self.assertEqual(order.status, Order.Status.PENDING)
                self.assertIsNone(order.closed_at)
                self.assertEqual(product.status, Product.Status.RESERVED)
                self.assertIsNone(newer.order_id)
                self.assertFalse(Notification.objects.filter(product=product, kind=Notification.Kind.ORDER_EXPIRED).exists())
                order.cancel(self.other_buyer)

    def test_repeated_chat_reads_expire_at_deadline_once_and_preserve_history(self):
        for endpoint in CHAT_READS:
            with self.subTest(endpoint=endpoint):
                self.clock.return_value = self.now
                product = self.make_product()
                chat, older, newer, order = self.held_chat(product)
                finances = self.financial_state()
                self.clock.return_value = order.expires_at
                for _ in range(2):
                    self.assertEqual(self.read_chat(endpoint, chat).status_code, 200)
                self.assert_expired_once(order)
                product.refresh_from_db()
                older.refresh_from_db()
                newer.refresh_from_db()
                self.assertEqual(product.status, Product.Status.AVAILABLE)
                self.assertEqual(older.order_id, order.pk)
                self.assertIsNone(newer.order_id)
                self.assertTrue(Message.objects.filter(pk=older.message_id).exists())
                response = self.read_chat('message-list', chat)
                self.assertEqual(response.data[0]['offer']['status'], 'active')
                self.assertEqual(self.financial_state(), finances)

    def test_chat_cleanup_leaves_unrelated_listings_reserved(self):
        chat, _, _, order = self.held_chat()
        unrelated_product = self.make_product(seller=self.outsider)
        Conversation.objects.create(product=unrelated_product, buyer=self.other_buyer)
        unrelated_order = Order.place(self.other_buyer, unrelated_product.pk, is_delivery=False)
        Order.objects.filter(pk=unrelated_order.pk).update(expires_at=order.expires_at)
        self.clock.return_value = order.expires_at
        for endpoint in CHAT_READS:
            self.assertEqual(self.read_chat(endpoint, chat).status_code, 200)
            unrelated_order.refresh_from_db()
            unrelated_product.refresh_from_db()
            self.assertEqual(unrelated_order.status, Order.Status.PENDING)
            self.assertIsNone(unrelated_order.closed_at)
            self.assertEqual(unrelated_product.status, Product.Status.RESERVED)
        self.assert_expired_once(order)

    def test_unauthorized_and_anonymous_reads_cannot_trigger_cleanup(self):
        _, _, _, order = self.held_chat()
        self.clock.return_value = order.expires_at
        for endpoint in CHAT_READS:
            with self.subTest(endpoint=endpoint):
                anonymous = APIClient().get(self.chat_url(endpoint))
                self.assertEqual(anonymous.status_code, 403)
                response = self.read_chat(endpoint, user=self.outsider)
                if endpoint == 'conversation-list':
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.data, [])
                else:
                    self.assertEqual(response.status_code, 404)
                order.refresh_from_db()
                self.assertEqual(order.status, Order.Status.PENDING)
        self.assertFalse(Notification.objects.filter(kind=Notification.Kind.ORDER_EXPIRED).exists())

    def test_paid_and_completed_orders_are_not_expired_by_chat_reads(self):
        for completed in (False, True):
            with self.subTest(completed=completed):
                self.clock.return_value = self.now
                product = self.make_product()
                chat, _, _, order = self.held_chat(product)
                order.mark_paid()
                if completed:
                    order.complete(self.other_buyer)
                expected_status, closed_at = order.status, order.closed_at
                finances = self.financial_state()
                self.clock.return_value = order.expires_at
                for endpoint in CHAT_READS:
                    self.assertEqual(self.read_chat(endpoint, chat).status_code, 200)
                order.refresh_from_db()
                product.refresh_from_db()
                self.assertEqual((order.status, order.closed_at), (expected_status, closed_at))
                self.assertEqual(product.status, Product.Status.SOLD)
                self.assertFalse(Notification.objects.filter(product=product, kind=Notification.Kind.ORDER_EXPIRED).exists())
                self.assertEqual(self.financial_state(), finances)

    def test_cleanup_does_not_restore_a_soft_deleted_listing(self):
        chat, _, _, order = self.held_chat()
        self.product.soft_delete()
        deleted_at = self.product.deleted_at
        self.clock.return_value = order.expires_at
        for endpoint in CHAT_READS:
            self.assertEqual(self.read_chat(endpoint, chat).status_code, 200)
        self.product.refresh_from_db()
        self.assertTrue(self.product.is_deleted)
        self.assertEqual(self.product.deleted_at, deleted_at)
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())
        response = self.read_chat('message-list', chat)
        self.assertEqual(response.data[0]['offer']['status'], 'unavailable')
        self.assert_expired_once(order)

    def test_late_database_failure_rolls_back_offer_and_expiration_cleanup(self):
        _, _, _, order = self.held_chat()
        self.clock.return_value = order.expires_at
        counts = (Message.objects.count(), Offer.objects.count(), Notification.objects.count())
        finances = self.financial_state()
        with patch('chat.offers.Conversation.save', side_effect=IntegrityError('Failed final write')):
            with self.assertRaises(IntegrityError):
                self.make_offer(price='45.00')
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertIsNone(order.closed_at)
        self.assertEqual(self.product.status, Product.Status.RESERVED)
        self.assertEqual((Message.objects.count(), Offer.objects.count(), Notification.objects.count()), counts)
        self.assertEqual(self.financial_state(), finances)
        self.make_offer(price='45.00')
        self.assert_expired_once(order)

    def test_database_constraints_reject_invalid_offer_prices_without_serializer(self):
        for price, constraint in (('-0.01', 'offer_price_nonnegative'), ('100.01', 'offer_price_within_original')):
            with self.subTest(price=price):
                message = Message.objects.create(conversation=self.conversation, sender=self.seller, type='offer')
                with self.assertRaises(IntegrityError) as error:
                    with transaction.atomic():
                        Offer.objects.create(
                            message=message, price=Decimal(price), original_price=Decimal('100.00'),
                            expires_at=self.now + timedelta(minutes=30),
                        )
                self.assertIn(constraint, str(error.exception))
                self.assertFalse(Offer.objects.filter(message=message).exists())


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class OfferCleanupRaceTests(OfferDatabaseFixture, TransactionTestCase):
    def run_concurrently(self, *operations):
        barrier = Barrier(len(operations))

        def run(operation):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return operation()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(operations)) as pool:
            futures = [pool.submit(run, operation) for operation in operations]
            return [future.result(timeout=20) for future in futures]

    def test_simultaneous_chat_reads_expire_and_notify_once(self):
        chat, _, _, order = self.held_chat()
        self.clock.return_value = order.expires_at

        def read():
            buyer = User.objects.get(pk=self.buyer.pk)
            return self.read_chat('message-list', chat, user=buyer).status_code

        self.assertEqual(self.run_concurrently(read, read), [200, 200])
        self.assert_expired_once(order)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)
        self.assertFalse(Transaction.objects.exists())

    def test_competing_buyers_accepting_distinct_offers_reserve_only_once(self):
        first = self.make_offer()
        other_chat = Conversation.objects.create(product=self.product, buyer=self.other_buyer)
        second = self.make_offer(other_chat, price='45.00')

        def accept(buyer_id, offer_id):
            buyer = User.objects.get(pk=buyer_id)
            try:
                order = Order.place(buyer, self.product.pk, is_delivery=False, offer_id=offer_id)
                return order.pk
            except ReservationError:
                return None

        results = self.run_concurrently(
            lambda: accept(self.buyer.pk, first.pk),
            lambda: accept(self.other_buyer.pk, second.pk),
        )
        winners = [pk for pk in results if pk is not None]
        self.assertEqual(len(winners), 1)
        winner = Order.objects.get(pk=winners[0])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(winner.status, Order.Status.PENDING)
        linked = Offer.objects.get(order=winner)
        self.assertEqual(linked.message.conversation.buyer_id, winner.buyer_id)
        self.assertEqual(linked.price, winner.price)
        self.assertEqual(Offer.objects.filter(order__isnull=False).count(), 1)
        self.assertEqual(Notification.objects.filter(kind=Notification.Kind.ORDER_PLACED).count(), 1)
        self.assertEqual(Product.objects.get(pk=self.product.pk).status, Product.Status.RESERVED)
        self.assertFalse(Transaction.objects.exists())

    def test_chat_cleanup_racing_acceptance_preserves_the_new_reservation(self):
        chat, _, newer, old_order = self.held_chat()
        self.clock.return_value = old_order.expires_at

        def read():
            buyer = User.objects.get(pk=self.buyer.pk)
            return self.read_chat('message-list', chat, user=buyer).status_code

        def accept():
            buyer = User.objects.get(pk=self.buyer.pk)
            return Order.place(buyer, self.product.pk, is_delivery=False, offer_id=newer.pk).pk

        status, new_order_id = self.run_concurrently(read, accept)
        self.assertEqual(status, 200)
        self.assert_expired_once(old_order)
        new_order = Order.objects.get(pk=new_order_id)
        newer.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(new_order.status, Order.Status.PENDING)
        self.assertEqual(newer.order_id, new_order.pk)
        self.assertEqual(self.product.status, Product.Status.RESERVED)
        self.assertEqual(Order.objects.filter(product=self.product, status='pending').count(), 1)
        self.assertFalse(Transaction.objects.exists())
