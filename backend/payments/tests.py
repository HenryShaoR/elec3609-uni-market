from decimal import Decimal
import hashlib
import hmac
import json
import time
from unittest.mock import patch
import stripe

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import Notification, User
from catalog.models import Category, Product
from orders.models import Order


def make_user(username):
    return User.objects.create_user(
        username=username, email=f'{username}@sydney.edu.au', password='Market!2026'
    )


class CheckoutSessionTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.buyer = make_user('buyer')
        self.other = make_user('other')
        self.category, _ = Category.objects.get_or_create(name='Electronics')
        self.product = Product.objects.create(
            seller=self.seller, category=self.category, title='Laptop',
            description='Working well', price=Decimal('500.00'), condition='good'
        )
        self.order = Order.place(self.buyer, self.product.id)
        
        self.client = APIClient()
        self.client.force_authenticate(user=self.buyer)

    @patch('stripe.checkout.Session.create')
    def test_checkout_session_success(self, mock_create):
        mock_create.return_value.url = 'https://checkout.stripe.com/test'
        
        from django.conf import settings
        url = reverse('payments:checkout', args=[self.order.number])
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['url'], 'https://checkout.stripe.com/test')
        
        mock_create.assert_called_once_with(
            payment_method_types=['card'],
            line_items=[
                {
                    'price_data': {
                        'currency': 'aud',
                        'product_data': {
                            'name': self.order.product.title,
                        },
                        'unit_amount': 50000,
                    },
                    'quantity': 1,
                },
                {
                    'price_data': {
                        'currency': 'aud',
                        'product_data': {
                            'name': 'Service Surcharge (5%)',
                        },
                        'unit_amount': 2500,
                    },
                    'quantity': 1,
                }
            ],
            mode='payment',
            success_url=f"{settings.FRONTEND_URLS[0].rstrip('/')}/orders/{self.order.number}",
            cancel_url=f"{settings.FRONTEND_URLS[0].rstrip('/')}/orders/{self.order.number}",
            customer_email=self.buyer.email,
            metadata={'order_number': self.order.number},
            payment_intent_data={
                'metadata': {'order_number': self.order.number},
            },
        )

    @patch('stripe.checkout.Session.create')
    def test_checkout_session_with_origin_header(self, mock_create):
        mock_create.return_value.url = 'https://checkout.stripe.com/test'
        url = reverse('payments:checkout', args=[self.order.number])
        response = self.client.post(url, HTTP_ORIGIN='http://localhost:5173')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        call_kwargs = mock_create.call_args.kwargs
        self.assertEqual(
            call_kwargs['success_url'],
            f"http://localhost:5173/orders/{self.order.number}",
        )
        self.assertEqual(
            call_kwargs['cancel_url'],
            f"http://localhost:5173/orders/{self.order.number}",
        )

    def test_checkout_session_not_buyer(self):
        self.client.force_authenticate(user=self.seller)
        url = reverse('payments:checkout', args=[self.order.number])
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data['detail'], 'Only the buyer can initiate payment.')

    def test_checkout_session_order_not_found(self):
        url = reverse('payments:checkout', args=['UM-INVALID'])
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_checkout_session_not_pending(self):
        self.order.status = Order.Status.PAID
        self.order.save()
        
        url = reverse('payments:checkout', args=[self.order.number])
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['detail'], 'Order is not pending.')

    @patch('stripe.checkout.Session.create')
    def test_checkout_session_stripe_error(self, mock_create):
        mock_create.side_effect = stripe.error.StripeError('Stripe is down')
        
        url = reverse('payments:checkout', args=[self.order.number])
        with self.assertLogs('payments.views', level='ERROR') as logs:
            response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual(response.data['detail'], 'Unexpected error when communicating with Stripe.')
        self.assertIn('Stripe is down', logs.output[0])

class StripeWebhookTests(TestCase):
    def setUp(self):
        self.seller = make_user('webhook_seller')
        self.buyer = make_user('webhook_buyer')
        self.category, _ = Category.objects.get_or_create(name='Furniture')
        self.product = Product.objects.create(
            seller=self.seller, category=self.category, title='Desk',
            description='Nice desk', price=Decimal('100.00'), condition='good'
        )
        self.order = Order.place(self.buyer, self.product.id)
        self.url = reverse('payments:webhook')
        self.client = APIClient()

    def make_event(self, event_type, order_number='default'):
        if order_number == 'default':
            order_number = self.order.number
            
        class MockMetadata:
            def __init__(self, data):
                self.data = data
            def to_dict(self):
                return self.data
                
        class MockSession:
            id = 'cs_test_123'
            payment_intent = 'pi_test_123'
            metadata = MockMetadata({'order_number': order_number} if order_number is not None else {})
            
            def get(self, key):
                if key == 'payment_intent':
                    return self.payment_intent
                elif key == 'shipping_details':
                    return None
                return None
                
            def to_dict(self):
                return {
                    'metadata': {'order_number': order_number} if order_number is not None else {},
                    'payment_intent': self.payment_intent,
                    'shipping_details': None,
                    'payment_status': 'paid'
                }
                
        class MockData:
            object = MockSession()
            
        class MockEvent:
            pass
            
        event = MockEvent()
        event.id = 'evt_test_123'
        event.type = event_type
        event.data = MockData()
            
        return event

    @override_settings(STRIPE_WEBHOOK_SECRET='whsec_test_checkout')
    def test_signed_checkout_updates_order_once_and_detail_returns_paid(self):
        payload = json.dumps({
            'id': 'evt_checkout_paid',
            'object': 'event',
            'type': 'checkout.session.completed',
            'data': {'object': {
                'id': 'cs_test_paid',
                'object': 'checkout.session',
                'payment_status': 'paid',
                'payment_intent': 'pi_test_paid',
                'metadata': {'order_number': self.order.number},
            }},
        })
        timestamp = int(time.time())
        signature = hmac.new(
            b'whsec_test_checkout', f'{timestamp}.{payload}'.encode(), hashlib.sha256
        ).hexdigest()
        for _ in range(2):
            response = self.client.post(
                self.url, data=payload, content_type='application/json',
                HTTP_STRIPE_SIGNATURE=f't={timestamp},v1={signature}',
            )
            self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PAID)
        self.assertEqual(self.product.status, Product.Status.SOLD)
        self.assertEqual(Notification.objects.filter(
            user=self.seller, kind=Notification.Kind.ORDER_PAID
        ).count(), 1)
        self.client.force_authenticate(user=self.buyer)
        response = self.client.get(reverse('orders:order-detail', args=[self.order.number]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'paid')

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_retry_after_completion_does_not_refund(self, mock_construct, mock_refund):
        mock_construct.return_value = self.make_event('checkout.session.completed')
        self.assertEqual(self.client.post(self.url, {}, format='json').status_code, 200)
        self.order.refresh_from_db()
        self.order.complete(self.buyer)
        self.assertEqual(self.client.post(self.url, {}, format='json').status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.COMPLETED)
        mock_refund.assert_not_called()

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_paid_under_review_webhook_retry_preserves_pause(self, mock_construct, mock_refund):
        from moderation.models import Report
        Report.objects.create(reporter=self.buyer, product=self.product, order=self.order, reason='scam')
        mock_construct.return_value = self.make_event('checkout.session.completed')
        self.assertEqual(self.client.post(self.url, {}, format='json').status_code, 200)
        self.order.refresh_from_db()
        paid_at = self.order.paid_at
        self.assertEqual(self.order.status, Order.Status.UNDER_REVIEW)
        self.assertIsNone(self.order.completion_due_at)
        self.assertEqual(self.client.post(self.url, {}, format='json').status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.paid_at, paid_at)
        self.assertEqual(self.order.status, Order.Status.UNDER_REVIEW)
        self.assertEqual(Notification.objects.filter(kind=Notification.Kind.ORDER_PAID).count(), 1)
        mock_refund.assert_not_called()

    @patch('stripe.Webhook.construct_event')
    def test_unpaid_checkout_event_does_not_start_timer(self, mock_construct):
        event = self.make_event('checkout.session.completed')
        original = event.data.object.to_dict()
        original['payment_status'] = 'unpaid'
        event.data.object.to_dict = lambda: original
        mock_construct.return_value = event
        self.assertEqual(self.client.post(self.url, {}, format='json').status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)
        self.assertIsNone(self.order.paid_at)
        self.assertIsNone(self.order.completion_due_at)

    @patch('stripe.Webhook.construct_event')
    def test_webhook_invalid_payload(self, mock_construct):
        mock_construct.side_effect = ValueError('Invalid payload')
        response = self.client.post(self.url, data={}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch('stripe.Webhook.construct_event')
    def test_webhook_invalid_signature(self, mock_construct):
        mock_construct.side_effect = stripe.error.SignatureVerificationError('Invalid sig', 'sig', 'payload')
        response = self.client.post(self.url, data={}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch('stripe.Webhook.construct_event')
    def test_webhook_unhandled_event(self, mock_construct):
        mock_construct.return_value = self.make_event('payment_intent.succeeded')
        response = self.client.post(self.url, data={}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)

    @patch('orders.models.send_badge_update', side_effect=RuntimeError('Redis unavailable'))
    @patch('stripe.Webhook.construct_event')
    def test_badge_failure_does_not_undo_payment(self, mock_construct, mock_badge):
        mock_construct.return_value = self.make_event('checkout.session.completed')
        with self.assertLogs(level='ERROR'):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(self.url, data={}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PAID)
        mock_badge.assert_called_once_with(self.buyer.id, self.seller.id)

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_success_mark_paid(self, mock_construct, mock_refund):
        mock_construct.return_value = self.make_event('checkout.session.completed')
        response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PAID)
        mock_refund.assert_not_called()

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_missing_order_number(self, mock_construct, mock_refund):
        mock_construct.return_value = self.make_event('checkout.session.completed', order_number=None)
        with self.assertLogs('payments.views', level='ERROR') as logs:
            response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('missing order_number', logs.output[0])
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)
        mock_refund.assert_not_called()

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_order_does_not_exist(self, mock_construct, mock_refund):
        mock_construct.return_value = self.make_event('checkout.session.completed', order_number='UM-INVALID')
        with self.assertLogs('payments.views', level='ERROR') as logs:
            response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('order not found', logs.output[0])
        mock_refund.assert_called_once_with(payment_intent='pi_test_123')

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_order_already_expired(self, mock_construct, mock_refund):
        self.order.status = Order.Status.EXPIRED
        self.order.save()
        
        mock_construct.return_value = self.make_event('checkout.session.completed')
        response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_refund.assert_called_once_with(payment_intent='pi_test_123')

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_order_already_paid(self, mock_construct, mock_refund):
        self.order.status = Order.Status.PAID
        self.order.save()
        
        mock_construct.return_value = self.make_event('checkout.session.completed')
        response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_refund.assert_not_called()

    @patch('orders.models.Order.mark_paid')
    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_order_expires_during_mark_paid(self, mock_construct, mock_refund, mock_mark_paid):
        from orders.models import ReservationError
        mock_mark_paid.side_effect = ReservationError('Expired')
        mock_construct.return_value = self.make_event('checkout.session.completed')
        
        response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_refund.assert_called_once_with(payment_intent='pi_test_123')

class StripeConnectTests(TestCase):
    def setUp(self):
        self.user = make_user('connect_user')
        self.url = reverse('payments:connect')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    @patch('stripe.AccountLink.create')
    @patch('stripe.Account.create')
    def test_connect_stripe_new_account(self, mock_acct_create, mock_link_create):
        mock_acct_create.return_value.id = 'acct_123'
        mock_link_create.return_value.url = 'https://connect.stripe.com/setup/s/123'

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['url'], 'https://connect.stripe.com/setup/s/123')
        
        self.user.refresh_from_db()
        self.assertEqual(self.user.stripe_account_id, 'acct_123')
        
        mock_acct_create.assert_called_once_with(
            type='express', 
            email=self.user.email,
            business_type="individual",
            capabilities={"transfers": {"requested": True}},
        )
        mock_link_create.assert_called_once()

    @patch('stripe.AccountLink.create')
    def test_connect_stripe_existing_account(self, mock_link_create):
        self.user.stripe_account_id = 'acct_456'
        self.user.save()
        
        mock_link_create.return_value.url = 'https://connect.stripe.com/setup/s/456'

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['url'], 'https://connect.stripe.com/setup/s/456')
        
        mock_link_create.assert_called_once()

    @patch('stripe.Account.delete')
    def test_disconnect_stripe(self, mock_acct_delete):
        self.user.stripe_account_id = 'acct_789'
        self.user.save()

        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.user.refresh_from_db()
        self.assertEqual(self.user.stripe_account_id, '')
        mock_acct_delete.assert_called_once_with('acct_789')


class PayoutTests(TestCase):
    def setUp(self):
        self.user = make_user('payout_user')
        self.user.stripe_account_id = 'acct_pay'
        self.user.balance = Decimal('150.00')
        self.user.save()
        
        self.url = reverse('payments:payout')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    @patch('stripe.Transfer.create')
    def test_payout_success(self, mock_transfer):
        response = self.client.post(self.url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['detail'], 'Transfer successful.')
        
        self.user.refresh_from_db()
        self.assertEqual(self.user.balance, Decimal('0.00'))
        
        mock_transfer.assert_called_once_with(
            amount=15000,
            currency='aud',
            destination='acct_pay',
            description='Payout from UniTrade'
        )

    def test_payout_no_stripe_account(self):
        self.user.stripe_account_id = ''
        self.user.save()
        
        response = self.client.post(self.url)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['detail'], 'No Stripe account connected.')

    def test_payout_no_balance(self):
        self.user.balance = Decimal('0.00')
        self.user.save()
        
        response = self.client.post(self.url)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['detail'], 'No balance to transfer.')


class TransactionTests(TestCase):
    def setUp(self):
        self.user = make_user('tx_user')
        self.url = reverse('payments:transactions')
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_list_transactions(self):
        from .models import Transaction
        Transaction.objects.create(
            user=self.user,
            amount=Decimal('50.00'),
            type=Transaction.TransactionType.EARNING,
            description='Test earning'
        )
        
        response = self.client.get(self.url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['amount'], '50.00')
        self.assertEqual(response.data[0]['type'], 'earning')
        self.assertEqual(response.data[0]['description'], 'Test earning')
