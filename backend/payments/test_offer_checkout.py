"""Checkout and webhook regressions for personalised and no-cost offers."""

import hashlib
import hmac
import json
import time
from decimal import Decimal
from unittest.mock import patch

import stripe
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import Notification
from catalog.models import Product
from chat.models import Conversation, Offer
from chat.test_offer_database import IN_MEMORY_CHANNELS, OfferDatabaseFixture
from orders.models import Order
from payments.models import Transaction


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class OfferCheckoutTests(OfferDatabaseFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(self.buyer)
        checkout = patch('payments.views.stripe.checkout.Session.create')
        self.checkout = checkout.start()
        self.addCleanup(checkout.stop)
        self.checkout.return_value.url = 'https://checkout.stripe.com/test-offer'
        refund = patch('payments.views.stripe.Refund.create')
        self.refund = refund.start()
        self.addCleanup(refund.stop)

    def reserve(self, price='60.00', delivery=False, chat=None):
        offer = self.make_offer(chat, price=price)
        order = Order.place(self.buyer, offer.message.conversation.product_id, is_delivery=delivery, offer_id=offer.pk)
        return offer, order

    def start_checkout(self, order):
        return self.client.post(reverse('payments:checkout', args=[order.number]))

    def webhook(self, order, payment_status='paid', amount_total=6300, payment_intent='pi_offer'):
        event = stripe.Event.construct_from({
            'id': 'evt_offer', 'type': 'checkout.session.completed',
            'data': {'object': {
                'id': 'cs_offer', 'metadata': {'order_number': order.number},
                'payment_status': payment_status, 'amount_total': amount_total,
                'payment_intent': payment_intent,
            }},
        }, None)
        with patch('payments.views.stripe.Webhook.construct_event', return_value=event):
            return self.client.post(reverse('payments:webhook'), {}, format='json')

    def test_zero_price_with_delivery_still_uses_paid_checkout(self):
        _, order = self.reserve(price='0.00', delivery=True)
        self.assertEqual(self.start_checkout(order).status_code, 200)
        kwargs = self.checkout.call_args.kwargs
        self.assertEqual([item['price_data']['unit_amount'] for item in kwargs['line_items']], [0, 1000, 50])
        self.assertIn('payment_intent_data', kwargs)
        self.assertIn('shipping_address_collection', kwargs)
        self.assertNotIn('customer_creation', kwargs)
        self.assertEqual(Order.objects.get(pk=order.pk).status, Order.Status.PENDING)

    def test_card_minimum_is_checked_after_surcharge_at_the_cent_boundary(self):
        for price, expected in (('0.47', 400), ('0.48', 200)):
            with self.subTest(price=price):
                product = self.make_product()
                chat = Conversation.objects.create(product=product, buyer=self.buyer)
                _, order = self.reserve(price=price, chat=chat)
                self.checkout.reset_mock()
                self.assertEqual(self.start_checkout(order).status_code, expected)
                if expected == 400:
                    self.checkout.assert_not_called()
                else:
                    amounts = [item['price_data']['unit_amount'] for item in self.checkout.call_args.kwargs['line_items']]
                    self.assertEqual(amounts, [48, 2])

    def test_opening_checkout_keeps_funds_and_reservation_pending(self):
        offer, order = self.reserve()
        finances = self.financial_state()
        self.assertEqual(self.start_checkout(order).status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertIsNone(order.paid_at)
        self.assertEqual(Offer.objects.get(pk=offer.pk).order_id, order.pk)
        self.assertEqual(Product.objects.get(pk=self.product.pk).status, Product.Status.RESERVED)
        self.assertFalse(Notification.objects.filter(kind=Notification.Kind.ORDER_PAID).exists())
        self.assertEqual(self.financial_state(), finances)

    def test_checkout_failure_can_be_retried_without_another_reservation(self):
        offer, order = self.reserve()
        self.checkout.side_effect = RuntimeError('Temporary Stripe failure')
        with self.assertLogs('payments.views', level='ERROR'):
            self.assertEqual(self.start_checkout(order).status_code, 500)
        self.checkout.side_effect = None
        self.assertEqual(self.start_checkout(order).status_code, 200)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(Offer.objects.get(pk=offer.pk).order_id, order.pk)
        self.assertEqual(Order.objects.get(pk=order.pk).status, Order.Status.PENDING)
        self.assertFalse(Transaction.objects.exists())

    def test_no_cost_webhook_cannot_pay_a_positive_order(self):
        _, order = self.reserve()
        with self.assertLogs('payments.views', level='ERROR'):
            response = self.webhook(order, payment_status='no_payment_required', amount_total=0, payment_intent=None)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.get(pk=order.pk).status, Order.Status.PENDING)
        self.assertEqual(Product.objects.get(pk=self.product.pk).status, Product.Status.RESERVED)
        self.refund.assert_not_called()
        self.assertFalse(Transaction.objects.exists())

    def test_no_payment_required_with_nonzero_amount_is_not_confirmed(self):
        _, order = self.reserve(price='0.00')
        response = self.webhook(order, payment_status='no_payment_required', amount_total=1, payment_intent=None)
        self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertIsNone(order.paid_at)
        self.assertFalse(Notification.objects.filter(kind=Notification.Kind.ORDER_PAID).exists())

    def test_expired_free_offer_does_not_become_paid_from_a_late_webhook(self):
        _, order = self.reserve(price='0.00')
        self.clock.return_value = order.expires_at
        response = self.webhook(order, payment_status='no_payment_required', amount_total=0, payment_intent=None)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(Order.objects.get(pk=order.pk).paid_at)
        self.assertFalse(Notification.objects.filter(kind=Notification.Kind.ORDER_PAID).exists())
        self.refund.assert_not_called()
        self.read_chat('message-list')
        self.assertEqual(Order.objects.get(pk=order.pk).status, Order.Status.EXPIRED)
        self.assertEqual(Product.objects.get(pk=self.product.pk).status, Product.Status.AVAILABLE)

    def test_late_paid_offer_refunds_without_replacing_another_buyers_hold(self):
        _, _, newer, old_order = self.held_chat()
        self.clock.return_value = old_order.expires_at
        replacement = Order.place(self.buyer, self.product.pk, is_delivery=False, offer_id=newer.pk)
        finances = self.financial_state()
        response = self.webhook(old_order, amount_total=5250, payment_intent='pi_late_offer')
        self.assertEqual(response.status_code, 200)
        self.refund.assert_called_once_with(payment_intent='pi_late_offer')
        self.assertEqual(Order.objects.get(pk=old_order.pk).status, Order.Status.EXPIRED)
        self.assertEqual(Order.objects.get(pk=replacement.pk).status, Order.Status.PENDING)
        self.assertEqual(Offer.objects.get(pk=newer.pk).order_id, replacement.pk)
        self.assertEqual(Product.objects.get(pk=self.product.pk).status, Product.Status.RESERVED)
        self.assertEqual(self.financial_state(), finances)

    @override_settings(STRIPE_WEBHOOK_SECRET='whsec_offer_test')
    def test_signed_free_checkout_is_paid_once_and_completes_without_credit(self):
        offer, order = self.reserve(price='0.00')
        payload = json.dumps({
            'id': 'evt_signed_free', 'object': 'event', 'type': 'checkout.session.completed',
            'data': {'object': {
                'id': 'cs_signed_free', 'object': 'checkout.session',
                'metadata': {'order_number': order.number}, 'payment_status': 'no_payment_required',
                'amount_total': 0, 'payment_intent': None,
            }},
        })
        timestamp = int(time.time())
        signature = hmac.new(b'whsec_offer_test', f'{timestamp}.{payload}'.encode(), hashlib.sha256).hexdigest()
        for _ in range(2):
            response = self.client.post(
                reverse('payments:webhook'), data=payload, content_type='application/json',
                HTTP_STRIPE_SIGNATURE=f't={timestamp},v1={signature}',
            )
            self.assertEqual(response.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertEqual(Notification.objects.filter(kind=Notification.Kind.ORDER_PAID).count(), 1)
        order.complete(self.buyer)
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.balance, Decimal('0.00'))
        self.assertEqual(Transaction.objects.get(order=order).amount, Decimal('0.00'))
        self.assertEqual(Offer.objects.get(pk=offer.pk).order_id, order.pk)
        self.refund.assert_not_called()
