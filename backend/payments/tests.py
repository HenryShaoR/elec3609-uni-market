from decimal import Decimal
from unittest.mock import patch
import stripe

from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from catalog.models import Category, Product
from orders.models import Order


def make_user(username):
    return User.objects.create_user(
        username=username, email=f'{username}@sydney.edu.au', password='Market!2026'
    )


class PaymentIntentTests(TestCase):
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

    @patch('stripe.PaymentIntent.create')
    def test_payment_intent_success(self, mock_create):
        mock_create.return_value.client_secret = 'secret_test_123'
        
        url = reverse('payments:payment-intent', args=[self.order.number])
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['clientSecret'], 'secret_test_123')
        
        # Verify stripe was called with correct amount (in cents)
        mock_create.assert_called_once_with(
            amount=50000, 
            currency='usd', 
            metadata={'order_number': self.order.number}
        )

    def test_payment_intent_not_buyer(self):
        self.client.force_authenticate(user=self.seller)
        url = reverse('payments:payment-intent', args=[self.order.number])
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data['detail'], 'Only the buyer can initiate payment.')

    def test_payment_intent_order_not_found(self):
        url = reverse('payments:payment-intent', args=['UM-INVALID'])
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_payment_intent_not_pending(self):
        self.order.status = Order.Status.PAID
        self.order.save()
        
        url = reverse('payments:payment-intent', args=[self.order.number])
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['detail'], 'Order is not pending.')

    @patch('stripe.PaymentIntent.create')
    def test_payment_intent_stripe_error(self, mock_create):
        mock_create.side_effect = stripe.error.StripeError('Stripe is down')
        
        url = reverse('payments:payment-intent', args=[self.order.number])
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['detail'], 'Stripe is down')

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
                
        class MockPaymentIntent:
            id = 'pi_test_123'
            metadata = MockMetadata({'order_number': order_number} if order_number is not None else {})

        class MockData:
            object = MockPaymentIntent()
            
        class MockEvent:
            pass
            
        event = MockEvent()
        event.type = event_type
        event.data = MockData()
            
        return event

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
        mock_construct.return_value = self.make_event('payment_intent.created')
        response = self.client.post(self.url, data={}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_success_mark_paid(self, mock_construct, mock_refund):
        mock_construct.return_value = self.make_event('payment_intent.succeeded')
        response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PAID)
        mock_refund.assert_not_called()

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_missing_order_number(self, mock_construct, mock_refund):
        mock_construct.return_value = self.make_event('payment_intent.succeeded', order_number=None)
        response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_refund.assert_not_called()

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_order_does_not_exist(self, mock_construct, mock_refund):
        mock_construct.return_value = self.make_event('payment_intent.succeeded', order_number='UM-INVALID')
        response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_refund.assert_called_once_with(payment_intent='pi_test_123')

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_order_already_expired(self, mock_construct, mock_refund):
        self.order.status = Order.Status.EXPIRED
        self.order.save()
        
        mock_construct.return_value = self.make_event('payment_intent.succeeded')
        response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_refund.assert_called_once_with(payment_intent='pi_test_123')

    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_order_already_paid(self, mock_construct, mock_refund):
        self.order.status = Order.Status.PAID
        self.order.save()
        
        mock_construct.return_value = self.make_event('payment_intent.succeeded')
        response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_refund.assert_not_called()

    @patch('orders.models.Order.mark_paid')
    @patch('stripe.Refund.create')
    @patch('stripe.Webhook.construct_event')
    def test_webhook_order_expires_during_mark_paid(self, mock_construct, mock_refund, mock_mark_paid):
        from orders.models import ReservationError
        mock_mark_paid.side_effect = ReservationError('Expired')
        mock_construct.return_value = self.make_event('payment_intent.succeeded')
        
        response = self.client.post(self.url, data={}, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_refund.assert_called_once_with(payment_intent='pi_test_123')
