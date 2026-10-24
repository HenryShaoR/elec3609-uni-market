"""Refund visibility and discounted-order settlement through real API reads."""

from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from chat.test_offer_database import IN_MEMORY_CHANNELS, OfferDatabaseFixture
from moderation.models import Report
from payments.models import Transaction
from .models import Order


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNELS)
class RefundAmountTests(OfferDatabaseFixture, TestCase):
    def setUp(self):
        super().setUp()
        offer = self.make_offer()
        self.order = Order.place(self.buyer, self.product.pk, is_delivery=True, offer_id=offer.pk)
        self.order.mark_paid()
        self.client = APIClient()

    def add_refund(self, amount, **overrides):
        fields = dict(
            user=self.buyer, amount=Decimal(amount), type=Transaction.TransactionType.REFUND,
            description=f'Refund for order {self.order.number} ({self.product.title})',
        )
        fields.update(overrides)
        return Transaction.objects.create(**fields)

    def detail(self, viewer):
        self.client.force_authenticate(viewer)
        response = self.client.get(reverse('orders:order-detail', args=[self.order.number]))
        self.assertEqual(response.status_code, 200)
        return response.data

    def test_order_without_refunds_returns_zero_for_both_participants(self):
        for viewer in (self.buyer, self.seller):
            with self.subTest(viewer=viewer.pk):
                self.assertEqual(self.detail(viewer)['refunded_amount'], '0.00')
        self.assertFalse(Transaction.objects.exists())

    def test_multiple_refund_entries_sum_exact_cents_without_changing_finances(self):
        for amount in ('0.01', '0.09', '12.34'):
            self.add_refund(amount)
        finances = self.financial_state()
        for viewer in (self.buyer, self.seller):
            for _ in range(2):
                self.assertEqual(self.detail(viewer)['refunded_amount'], '12.44')
        self.assertEqual(self.financial_state(), finances)

    def test_refund_query_excludes_other_users_types_and_similar_order_numbers(self):
        self.add_refund('7.25')
        self.add_refund('3.00', user=self.seller)
        self.add_refund('4.00', user=self.outsider)
        self.add_refund('5.00', type=Transaction.TransactionType.EARNING)
        self.add_refund('6.00', type=Transaction.TransactionType.WITHDRAWAL)
        self.add_refund('8.00', description=f'Refund for order {self.order.number}2 (Other order)')
        self.add_refund('9.00', description=f'Refund for order {self.order.number} without delimiter')
        self.assertEqual(self.detail(self.buyer)['refunded_amount'], '7.25')

    def test_listing_title_edit_does_not_hide_existing_refunds(self):
        self.add_refund('20.00')
        self.product.title = 'Updated bookshelf title'
        self.product.save(update_fields=['title'])
        detail = self.detail(self.buyer)
        self.assertEqual(detail['product']['title'], 'Updated bookshelf title')
        self.assertEqual(detail['refunded_amount'], '20.00')

    def test_order_list_keeps_each_orders_refund_separate(self):
        self.add_refund('15.00')
        second_product = self.make_product()
        second = Order.place(self.buyer, second_product.pk, is_delivery=False)
        second.mark_paid()
        self.add_refund('8.50', description=f'Refund for order {second.number} ({second_product.title})')
        for viewer in (self.buyer, self.seller):
            with self.subTest(viewer=viewer.pk):
                self.client.force_authenticate(viewer)
                response = self.client.get(reverse('orders:order-list'))
                self.assertEqual(response.status_code, 200)
                amounts = {order['number']: order['refunded_amount'] for order in response.data}
                self.assertEqual(amounts, {self.order.number: '15.00', second.number: '8.50'})

    def test_unrelated_user_cannot_read_refund_details(self):
        self.add_refund('20.00')
        finances = self.financial_state()
        self.client.force_authenticate(self.outsider)
        response = self.client.get(reverse('orders:order-detail', args=[self.order.number]))
        self.assertEqual(response.status_code, 404)
        listing = self.client.get(reverse('orders:order-list'))
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data, [])
        self.assertEqual(self.financial_state(), finances)

    def refund_through_moderation(self, amount):
        report = Report.objects.create(
            product=self.product, reporter=self.buyer, order=self.order, reason='misleading',
        )
        admin = User.objects.create_user(username='refund_admin', email='refund_admin@sydney.edu.au', is_staff=True)
        self.client.force_authenticate(admin)
        response = self.client.post(
            reverse('moderation:admin-report-resolve', args=[report.pk]),
            {'status': 'upheld', 'refund_amount': amount}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.buyer.refresh_from_db()
        self.seller.refresh_from_db()
        report.refresh_from_db()
        self.assertEqual(report.status, Report.Status.UPHELD)

    def test_partial_refund_uses_discounted_price_and_delivery(self):
        self.refund_through_moderation('20.00')
        self.assertEqual(self.order.total, Decimal('70.00'))
        self.assertEqual(self.order.status, Order.Status.COMPLETED)
        self.assertEqual(self.buyer.balance, Decimal('20.00'))
        self.assertEqual(self.seller.balance, Decimal('50.00'))
        self.assertEqual(Transaction.objects.get(type=Transaction.TransactionType.EARNING).amount, Decimal('50.00'))
        for viewer in (self.buyer, self.seller):
            self.assertEqual(self.detail(viewer)['refunded_amount'], '20.00')

    def test_full_refund_of_discounted_order_does_not_pay_the_seller(self):
        self.refund_through_moderation('70.00')
        self.assertEqual(self.order.status, Order.Status.REFUNDED)
        self.assertEqual(self.buyer.balance, Decimal('70.00'))
        self.assertEqual(self.seller.balance, Decimal('0.00'))
        self.assertFalse(Transaction.objects.filter(type=Transaction.TransactionType.EARNING).exists())
        self.assertEqual(Transaction.objects.filter(type=Transaction.TransactionType.REFUND).count(), 1)
        self.assertEqual(self.detail(self.buyer)['refunded_amount'], '70.00')
