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
        self.category = Category.objects.create(name='Electronics')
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
