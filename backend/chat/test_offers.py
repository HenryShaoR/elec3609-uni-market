from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

import stripe
from django.db import close_old_connections, connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import User
from catalog.models import Category, Product
from orders.models import Order, ReservationError
from .models import Conversation, Message, Offer
from .offers import create_offer
from .serializers import MessageSerializer


@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}})
class PersonalisedOfferTests(TestCase):
    def setUp(self):
        self.seller, self.buyer, self.other = [
            User.objects.create_user(username=name, email=f'{name}@sydney.edu.au', password='Market!2026')
            for name in ('offer_seller', 'offer_buyer', 'offer_other')
        ]
        self.product = Product.objects.create(
            seller=self.seller, category=Category.objects.create(name='Offers'),
            title='Study desk', description='Good desk', price='100.00', condition='good',
            allows_pickup=True, allows_delivery=True, delivery_fee='10.00',
        )
        self.conversation = Conversation.objects.create(product=self.product, buyer=self.buyer)
        self.client = APIClient()
        self.client.force_authenticate(self.buyer)

    def offer(self, price='60.00'):
        message, buyer_id = create_offer(self.seller, self.conversation.pk, {'price': price})
        self.assertEqual(buyer_id, self.buyer.pk)
        return Offer.objects.get(pk=message['offer']['id'])

    def reserve(self, offer, **extra):
        return self.client.post(reverse('orders:order-list'), {
            'product_id': self.product.pk, 'offer_id': offer.pk, 'is_delivery': False, **extra,
        }, format='json')

    def test_price_bounds_and_exact_thirty_minute_expiry(self):
        now = timezone.now()
        with patch('chat.offers.timezone.now', return_value=now):
            for price in ('0.00', '100.00'):
                offer = self.offer(price)
                self.assertEqual(offer.price, Decimal(price))
                self.assertEqual(offer.expires_at, now + timedelta(minutes=30))
        for price in ('-0.01', '100.01', '1.001', 'NaN', 'Infinity', None, 'bad'):
            with self.subTest(price=price), self.assertRaises(ValidationError):
                self.offer(price)
        self.assertEqual(Offer.objects.count(), 2)

    def test_only_trading_seller_can_send_offer(self):
        for user in (self.buyer, self.other):
            with self.assertRaises(ValidationError):
                create_offer(user, self.conversation.pk, {'price': '10'})
        self.seller.is_staff = True
        self.seller.save(update_fields=['is_staff'])
        with self.assertRaises(ValidationError):
            create_offer(self.seller, self.conversation.pk, {'price': '10'})
        self.assertFalse(Offer.objects.exists())

    def reserve_older_offer_for_other_buyer(self):
        conversation = Conversation.objects.create(product=self.product, buyer=self.other)
        with patch('django.utils.timezone.now', return_value=timezone.now() - timedelta(minutes=20)):
            message, _ = create_offer(self.seller, conversation.pk, {'price': '50.00'})
        offer = self.offer()
        reservation = Order.place(
            self.other, self.product.pk, is_delivery=False, offer_id=message['offer']['id'],
        )
        return offer, reservation

    def test_message_history_restores_valid_offer_after_other_reservation_expires(self):
        offer, reservation = self.reserve_older_offer_for_other_buyer()
        with patch('django.utils.timezone.now', return_value=reservation.expires_at):
            response = self.client.get(reverse('message-list', kwargs={'pk': self.conversation.pk}))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data[0]['offer']['status'], 'active')
            self.assertEqual(self.reserve(offer).status_code, 201)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Order.Status.EXPIRED)

    def assert_conversation_releases_expired_reservation(self, detail=False):
        _, reservation = self.reserve_older_offer_for_other_buyer()
        url = (
            reverse('conversation-detail', kwargs={'pk': self.conversation.pk})
            if detail else reverse('conversation-list')
        )
        with patch('django.utils.timezone.now', return_value=reservation.expires_at):
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        conversation = response.data if detail else response.data[0]
        self.assertEqual(conversation['product']['status'], Product.Status.AVAILABLE)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Order.Status.EXPIRED)

    def test_conversation_list_releases_expired_reservations(self):
        self.assert_conversation_releases_expired_reservation()

    def test_conversation_detail_releases_expired_reservations(self):
        self.assert_conversation_releases_expired_reservation(detail=True)

    def test_seller_can_offer_again_after_reservation_expires_without_reading_chat(self):
        _, reservation = self.reserve_older_offer_for_other_buyer()
        with patch('django.utils.timezone.now', return_value=reservation.expires_at):
            offer = self.offer()
            self.assertEqual(MessageSerializer(offer.message).data['offer']['status'], 'active')
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Order.Status.EXPIRED)

    def test_cannot_offer_reserved_sold_or_deleted_listing(self):
        for state in ('reserved', 'sold', 'deleted'):
            self.product.status = 'available' if state == 'deleted' else state
            self.product.is_deleted = state == 'deleted'
            self.product.save()
            with self.subTest(state=state), self.assertRaises(ValidationError):
                self.offer()

    def test_discounted_order_uses_server_price_and_original_deadline(self):
        offer = self.offer()
        response = self.reserve(offer, price='0.01', is_delivery=True)
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(number=response.data['number'])
        self.assertEqual(order.price, Decimal('60.00'))
        self.assertEqual(order.delivery_fee, Decimal('10.00'))
        self.assertEqual(order.expires_at, offer.expires_at)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, 'reserved')
        self.assertEqual(self.product.price, Decimal('100.00'))
        offer.refresh_from_db()
        self.assertEqual(MessageSerializer(offer.message).data['offer']['status'], 'accepted')
        retry = self.reserve(offer)
        self.assertEqual(retry.data['number'], order.number)
        self.assertEqual(Order.objects.count(), 1)

    def test_offer_cannot_be_used_by_another_buyer_or_for_another_product(self):
        offer = self.offer()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.reserve(offer).status_code, 409)
        self.client.force_authenticate(self.buyer)
        product = Product.objects.create(
            seller=self.seller, category=self.product.category, title='Other desk',
            price='100.00', condition='good',
        )
        self.assertEqual(self.reserve(offer, product_id=product.pk).status_code, 409)
        self.assertFalse(Order.objects.exists())

    def test_expiry_is_enforced_at_boundary_and_history_is_preserved(self):
        offer = self.offer()
        with patch('django.utils.timezone.now', return_value=offer.expires_at):
            response = self.reserve(offer)
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.data['reason'], 'offer_expired')
            self.assertEqual(MessageSerializer(offer.message).data['offer']['status'], 'expired')
        self.assertTrue(Message.objects.filter(pk=offer.message_id).exists())

    def test_other_buyer_reservation_blocks_offer(self):
        offer = self.offer()
        Order.place(self.other, self.product.pk, is_delivery=False)
        self.assertEqual(self.reserve(offer).status_code, 409)
        self.assertEqual(MessageSerializer(offer.message).data['offer']['status'], 'unavailable')

    def test_cancelled_offer_cannot_be_reused(self):
        offer = self.offer()
        order = Order.place(self.buyer, self.product.pk, is_delivery=False, offer_id=offer.pk)
        order.cancel(self.buyer)
        self.assertEqual(self.reserve(offer).status_code, 409)

    def test_rest_cannot_forge_offer_message(self):
        response = self.client.post(reverse('message-list', kwargs={'pk': self.conversation.pk}), {
            'type': 'offer', 'text': 'Free desk', 'offer': {'price': '0'},
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Message.objects.exists())

    @patch('stripe.checkout.Session.create')
    def test_stripe_receives_custom_price_and_delivery_surcharge(self, checkout):
        checkout.return_value.url = 'https://checkout.stripe.com/test-offer'
        offer = self.offer('42.50')
        order = Order.place(self.buyer, self.product.pk, is_delivery=True, offer_id=offer.pk)
        response = self.client.post(reverse('payments:checkout', args=[order.number]))
        self.assertEqual(response.status_code, 200)
        items = checkout.call_args.kwargs['line_items']
        self.assertEqual([item['price_data']['unit_amount'] for item in items], [4250, 1000, 262])

    @patch('stripe.checkout.Session.create')
    def test_expired_offer_cannot_open_checkout_or_be_marked_paid(self, checkout):
        offer = self.offer()
        order = Order.place(self.buyer, self.product.pk, is_delivery=False, offer_id=offer.pk)
        with patch('django.utils.timezone.now', return_value=offer.expires_at):
            self.assertEqual(self.client.post(reverse('payments:checkout', args=[order.number])).status_code, 409)
            with self.assertRaises(ReservationError):
                order.mark_paid()
        checkout.assert_not_called()

    @patch('stripe.checkout.Session.create')
    def test_zero_price_uses_stripe_no_cost_checkout(self, checkout):
        checkout.return_value.url = 'https://checkout.stripe.com/free-offer'
        offer = self.offer('0.00')
        order = Order.place(self.buyer, self.product.pk, is_delivery=False, offer_id=offer.pk)
        response = self.client.post(reverse('payments:checkout', args=[order.number]))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('payment_intent_data', checkout.call_args.kwargs)
        self.assertEqual(checkout.call_args.kwargs['customer_creation'], 'always')

    @patch('stripe.Webhook.construct_event')
    def test_free_checkout_webhook_marks_paid_idempotently(self, webhook):
        offer = self.offer('0.00')
        order = Order.place(self.buyer, self.product.pk, is_delivery=False, offer_id=offer.pk)
        webhook.return_value = stripe.Event.construct_from({
            'id': 'evt_free_offer', 'type': 'checkout.session.completed',
            'data': {'object': {
                'id': 'cs_free_offer', 'metadata': {'order_number': order.number},
                'payment_status': 'no_payment_required', 'amount_total': 0,
            }},
        }, None)
        for _ in range(2):
            self.assertEqual(self.client.post(reverse('payments:webhook'), {}, format='json').status_code, 200)
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, 'paid')
        self.assertEqual(self.product.status, 'sold')

    @patch('stripe.checkout.Session.create')
    def test_positive_total_below_stripe_minimum_is_explained(self, checkout):
        offer = self.offer('0.01')
        order = Order.place(self.buyer, self.product.pk, is_delivery=False, offer_id=offer.pk)
        response = self.client.post(reverse('payments:checkout', args=[order.number]))
        self.assertEqual(response.status_code, 400)
        self.assertIn('A$0.50', response.data['detail'])
        checkout.assert_not_called()


@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}})
class PersonalisedOfferRaceTests(TransactionTestCase):
    def test_concurrent_acceptance_creates_one_order(self):
        seller = User.objects.create_user(username='race_seller', email='race_seller@sydney.edu.au')
        buyer = User.objects.create_user(username='race_buyer', email='race_buyer@sydney.edu.au')
        product = Product.objects.create(
            seller=seller, category=Category.objects.create(name='Race'),
            title='Only one desk', price='100.00', condition='good',
        )
        conversation = Conversation.objects.create(product=product, buyer=buyer)
        message, _ = create_offer(seller, conversation.pk, {'price': '50.00'})
        offer_id = message['offer']['id']
        barrier = Barrier(2)

        def accept():
            close_old_connections()
            try:
                participant = User.objects.get(pk=buyer.pk)
                barrier.wait(timeout=10)
                return Order.place(participant, product.pk, is_delivery=False, offer_id=offer_id).pk
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: accept(), range(2)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(Order.objects.count(), 1)
