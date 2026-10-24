"""Offer selection, retry, and rollback behavior across the reservation API."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import Notification, User
from catalog.models import Product
from orders.models import Order
from .models import Conversation, Offer
from .test_offer_database import IN_MEMORY_CHANNELS, OfferDatabaseFixture


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class OfferLifecycleTests(OfferDatabaseFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(self.buyer)

    def accept(self, offer, **overrides):
        data = {'product_id': self.product.pk, 'offer_id': offer.pk, 'is_delivery': False}
        data.update(overrides)
        return self.client.post(reverse('orders:order-list'), data, format='json')

    def test_multiple_offers_survive_buyer_and_seller_history_reads(self):
        offers = []
        for offset, price in enumerate(('80.00', '65.25', '42.50')):
            self.clock.return_value = self.now + timedelta(seconds=offset)
            offers.append(self.make_offer(price=price))
        finances = self.financial_state()
        inbox = self.read_chat('conversation-list').data[0]
        self.assertEqual(inbox['unread_count'], 3)
        for viewer in (self.buyer, self.seller):
            history = self.read_chat('message-list', user=viewer)
            self.assertEqual(history.status_code, 200)
            self.assertEqual([row['offer']['id'] for row in history.data], [offer.pk for offer in offers])
            self.assertEqual([row['offer']['price'] for row in history.data], ['80.00', '65.25', '42.50'])
            self.assertTrue(all(row['offer']['status'] == 'active' for row in history.data))
        self.conversation.refresh_from_db()
        self.assertEqual((self.conversation.buyer_read_count, self.conversation.seller_read_count), (3, 3))
        self.assertFalse(Order.objects.exists())
        self.assertEqual(self.financial_state(), finances)

    def test_accepting_middle_offer_links_only_the_selected_price(self):
        first, selected, last = [self.make_offer(price=price) for price in ('80.00', '65.25', '42.50')]
        response = self.accept(selected, price='0.01')
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(number=response.data['number'])
        self.assertEqual(order.price, Decimal('65.25'))
        self.assertEqual(Offer.objects.get(pk=selected.pk).order_id, order.pk)
        self.assertFalse(Offer.objects.filter(pk__in=[first.pk, last.pk], order__isnull=False).exists())
        self.assertEqual(self.accept(last).status_code, 409)
        history = self.read_chat('message-list').data
        self.assertEqual({row['offer']['id']: row['offer']['status'] for row in history}, {
            first.pk: 'unavailable', selected.pk: 'accepted', last.pk: 'unavailable',
        })
        self.assertEqual(Order.objects.count(), 1)

    def test_cancelled_selection_leaves_other_offers_usable(self):
        selected, alternative = self.make_offer(price='70.00'), self.make_offer(price='60.00')
        first = self.accept(selected)
        cancelled = self.client.post(reverse('orders:order-cancel', args=[first.data['number']]))
        self.assertEqual(cancelled.status_code, 200)
        history = self.read_chat('message-list').data
        self.assertEqual({row['offer']['id']: row['offer']['status'] for row in history}, {
            selected.pk: 'unavailable', alternative.pk: 'active',
        })
        self.assertEqual(self.accept(selected).status_code, 409)
        second = self.accept(alternative)
        self.assertEqual(second.status_code, 201)
        self.assertNotEqual(first.data['number'], second.data['number'])
        self.assertEqual(Order.objects.filter(status=Order.Status.PENDING).count(), 1)

    @override_settings(ORDER_MAX_OPEN_PER_USER=1)
    def test_acceptance_retry_at_quota_keeps_original_delivery_and_order(self):
        offer = self.make_offer()
        first = self.accept(offer, is_delivery=True)
        retry = self.accept(offer, is_delivery=False)
        self.assertEqual((first.status_code, retry.status_code), (201, 201))
        self.assertEqual(first.data['number'], retry.data['number'])
        order = Order.objects.get(number=first.data['number'])
        self.assertEqual(order.delivery_fee, Decimal('10.00'))
        self.assertEqual(order.total, Decimal('70.00'))
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(Notification.objects.filter(kind=Notification.Kind.ORDER_PLACED).count(), 1)

    def test_invalid_offer_identifiers_leave_listing_and_ledger_unchanged(self):
        finances = self.financial_state()
        for value, expected in ((0, 400), (-1, 400), (None, 400), (True, 400), (1.5, 400), ('bad', 400), (999999, 409)):
            with self.subTest(offer_id=value):
                response = self.client.post(reverse('orders:order-list'), {
                    'product_id': self.product.pk, 'offer_id': value, 'is_delivery': False,
                }, format='json')
                self.assertEqual(response.status_code, expected)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)
        self.assertFalse(Order.objects.exists())
        self.assertFalse(Notification.objects.exists())
        self.assertEqual(self.financial_state(), finances)

    def test_offer_respects_current_delivery_methods_without_creating_bad_orders(self):
        for values, delivery in (
            ({'allows_delivery': False, 'delivery_fee': None}, True),
            ({'allows_pickup': False}, False),
            ({}, None),
        ):
            with self.subTest(values=values, delivery=delivery):
                product = self.make_product(**values)
                chat = Conversation.objects.create(product=product, buyer=self.buyer)
                offer = self.make_offer(chat)
                response = self.accept(offer, product_id=product.pk, is_delivery=delivery)
                self.assertEqual(response.status_code, 409)
                self.assertIsNone(Offer.objects.get(pk=offer.pk).order_id)
                self.assertEqual(Product.objects.get(pk=product.pk).status, Product.Status.AVAILABLE)
        self.assertFalse(Order.objects.exists())

    @override_settings(ORDER_RESERVATION_TTL_MINUTES=5)
    def test_shorter_reservation_policy_does_not_extend_to_offer_deadline(self):
        offer = self.make_offer()
        response = self.accept(offer)
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(number=response.data['number'])
        self.assertEqual(order.expires_at, self.now + timedelta(minutes=5))
        self.assertLess(order.expires_at, offer.expires_at)

    def test_accepting_near_expiry_does_not_restart_thirty_minute_window(self):
        offer = self.make_offer()
        self.clock.return_value = offer.expires_at - timedelta(seconds=1)
        response = self.accept(offer)
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(number=response.data['number'])
        self.assertEqual(order.expires_at, offer.expires_at)
        self.assertEqual(order.seconds_remaining, 1)

    def test_suspension_after_offer_creation_prevents_acceptance(self):
        offer = self.make_offer()
        User.objects.filter(pk=self.seller.pk).update(is_active=False)
        response = self.accept(offer)
        self.assertEqual(response.status_code, 409)
        self.assertFalse(Order.objects.exists())
        self.assertIsNone(Offer.objects.get(pk=offer.pk).order_id)
        self.assertEqual(Product.objects.get(pk=self.product.pk).status, Product.Status.AVAILABLE)

    def test_order_creation_rolls_back_if_linking_the_offer_fails(self):
        offer = self.make_offer()
        with patch('chat.models.Offer.save', side_effect=IntegrityError('Offer link failed')):
            with self.assertRaises(IntegrityError):
                Order.place(self.buyer, self.product.pk, is_delivery=False, offer_id=offer.pk)
        self.assertFalse(Order.objects.exists())
        self.assertFalse(Notification.objects.exists())
        self.assertIsNone(Offer.objects.get(pk=offer.pk).order_id)
        self.assertEqual(Product.objects.get(pk=self.product.pk).status, Product.Status.AVAILABLE)
        self.assertEqual(self.accept(offer).status_code, 201)

    def test_database_prevents_two_offers_from_linking_the_same_order(self):
        first, second = self.make_offer(), self.make_offer(price='50.00')
        order = Order.place(self.buyer, self.product.pk, is_delivery=False, offer_id=first.pk)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Offer.objects.filter(pk=second.pk).update(order=order)
        self.assertEqual(Offer.objects.get(pk=first.pk).order_id, order.pk)
        self.assertIsNone(Offer.objects.get(pk=second.pk).order_id)
