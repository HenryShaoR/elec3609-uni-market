from decimal import Decimal

from django.db.utils import IntegrityError
import threading

from django.db import connection
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Notification, User
from catalog.models import Category, Product
from orders.models import Order
from payments.models import Transaction

from .models import PeerReviewVote, Report


def make_user(name):
    return User.objects.create_user(
        username=name, email=f'{name}@sydney.edu.au', password='Market!2026'
    )


class ReportSetup(TestCase):
    def setUp(self):
        self.seller = make_user('reported')
        self.reporter = make_user('reporter')
        self.category = Category.objects.get_or_create(name='Books')[0]
        self.product = Product.objects.create(
            seller=self.seller, category=self.category, title='Dodgy textbook',
            description='Suspicious', price=Decimal('20.00'), condition='good',
        )
        self.url = reverse('moderation:report-list')

    def send(self, **overrides):
        body = {'product_id': self.product.id, 'reason': 'misleading'}
        body.update(overrides)
        return self.client.post(self.url, body, content_type='application/json')


class ReportModelTests(ReportSetup):
    def test_a_report_must_target_exactly_one_thing(self):
        with self.assertRaises(IntegrityError):
            Report.objects.create(reporter=self.reporter, reason='scam')

    def test_a_report_must_name_a_listing(self):
        report = Report.objects.create(
            reporter=self.reporter, product=self.product, reason='scam'
        )
        self.assertEqual(report.product, self.product)

    def test_resolving_records_the_outcome(self):
        report = Report.objects.create(
            reporter=self.reporter, product=self.product, reason='scam'
        )
        report.resolve(Report.Status.DISMISSED, 'Nothing wrong with it.')

        self.assertFalse(report.is_open)
        self.assertIsNotNone(report.resolved_at)
        self.assertEqual(report.resolution_note, 'Nothing wrong with it.')


class ReportApiTests(ReportSetup):
    def test_reporting_requires_a_login(self):
        self.assertEqual(self.send().status_code, 403)

    def test_a_reporter_can_flag_a_listing(self):
        self.client.force_login(self.reporter)
        response = self.send(detail='The photos are of a different item.')

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body['status'], 'open')
        self.assertEqual(body['reason_label'], 'Misleading description')
        self.assertEqual(body['product']['id'], self.product.id)

    def test_a_reason_is_required(self):
        self.client.force_login(self.reporter)
        response = self.client.post(
            self.url, {'product_id': self.product.id}, content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('reason', response.json())

    def test_other_needs_an_explanation(self):
        self.client.force_login(self.reporter)
        self.assertEqual(self.send(reason='other').status_code, 400)
        self.assertEqual(self.send(reason='other', detail='Odd').status_code, 201)

    def test_a_seller_cannot_report_their_own_listing(self):
        self.client.force_login(self.seller)
        self.assertEqual(self.send().status_code, 409)

    def test_the_same_listing_cannot_be_reported_twice_while_open(self):
        self.client.force_login(self.reporter)
        self.assertEqual(self.send().status_code, 201)
        self.assertEqual(self.send().status_code, 409)

    def test_a_resolved_report_frees_the_reporter_to_flag_it_again(self):
        self.client.force_login(self.reporter)
        self.send()
        Report.objects.filter(reporter=self.reporter).update(status='dismissed')
        self.assertEqual(self.send().status_code, 201)

    def test_reporting_a_missing_listing_is_a_404(self):
        self.client.force_login(self.reporter)
        self.assertEqual(self.send(product_id=999999).status_code, 404)

    def test_the_listing_is_untouched_by_a_report(self):
        self.client.force_login(self.reporter)
        self.send()
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)

    def test_a_reporter_only_sees_their_own_reports(self):
        other = make_user('nosy')
        Report.objects.create(
            reporter=other, product=self.product, reason='scam'
        )
        self.client.force_login(self.reporter)
        self.send()

        rows = self.client.get(self.url).json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['reason'], 'misleading')

    def test_the_status_is_visible_to_the_reporter(self):
        self.client.force_login(self.reporter)
        self.send()
        Report.objects.filter(reporter=self.reporter).update(
            status='upheld', resolution_note='Listing removed.'
        )

        row = self.client.get(self.url).json()[0]
        self.assertEqual(row['status_label'], 'Upheld')
        self.assertEqual(row['resolution_note'], 'Listing removed.')

    def test_cannot_report_unavailable_listing_unless_reporter_is_buyer_who_paid(self):
        self.product.status = Product.Status.SOLD
        self.product.save(update_fields=['status'])
        self.client.force_login(self.reporter)
        response = self.send()
        self.assertEqual(response.status_code, 403)
        self.assertIn('available or the order has been paid', response.json()['detail'])

    def test_reporter_can_report_sold_listing_if_they_paid_for_it(self):
        self.product.status = Product.Status.SOLD
        self.product.save(update_fields=['status'])
        Order.objects.create(
            product=self.product,
            buyer=self.reporter,
            seller=self.seller,
            price=Decimal('20.00'),
            delivery_fee=Decimal('5.00'),
            status=Order.Status.PAID,
            expires_at=timezone.now(),
        )
        self.client.force_login(self.reporter)
        response = self.send()
        self.assertEqual(response.status_code, 201)

    def test_reporter_cannot_report_with_unpaid_order(self):
        order = Order.objects.create(
            product=self.product,
            buyer=self.reporter,
            seller=self.seller,
            price=Decimal('20.00'),
            status=Order.Status.PENDING,
            expires_at=timezone.now(),
        )
        self.product.status = Product.Status.RESERVED
        self.product.save(update_fields=['status'])
        self.client.force_login(self.reporter)
        response = self.send(order_id=order.number)
        self.assertEqual(response.status_code, 403)

    def test_reporter_can_report_with_valid_paid_order_id(self):
        order = Order.objects.create(
            product=self.product,
            buyer=self.reporter,
            seller=self.seller,
            price=Decimal('20.00'),
            status=Order.Status.PAID,
            expires_at=timezone.now(),
        )
        self.product.status = Product.Status.SOLD
        self.product.save(update_fields=['status'])
        self.client.force_login(self.reporter)
        response = self.send(order_id=order.number)
        self.assertEqual(response.status_code, 201)


class AdminSetup(ReportSetup):
    def setUp(self):
        super().setUp()
        self.admin = make_user('themod')
        self.admin.is_staff = True
        self.admin.save(update_fields=['is_staff'])
        self.report = Report.objects.create(
            reporter=self.reporter, product=self.product, reason='scam'
        )


class AdminAccessTests(AdminSetup):
    def urls(self):
        return [
            reverse('moderation:admin-report-list'),
            reverse('moderation:admin-user-list'),
            reverse('moderation:admin-listing-list'),
        ]

    def test_visitors_are_shut_out(self):
        for url in self.urls():
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_ordinary_members_are_shut_out(self):
        self.client.force_login(self.reporter)
        for url in self.urls():
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_an_administrator_gets_in(self):
        self.client.force_login(self.admin)
        for url in self.urls():
            self.assertEqual(self.client.get(url).status_code, 200)


class AdminReportTests(AdminSetup):
    def resolve_url(self):
        return reverse('moderation:admin-report-resolve', args=[self.report.id])

    def test_the_queue_shows_who_reported_and_who_is_selling(self):
        self.client.force_login(self.admin)
        row = self.client.get(reverse('moderation:admin-report-list')).json()[0]

        self.assertEqual(row['reporter']['username'], 'reporter')
        self.assertEqual(row['seller']['username'], 'reported')
        self.assertIsNone(row['conversation_id'])

    def test_the_queue_shows_conversation_id_if_conversation_exists(self):
        from chat.models import Conversation
        conv = Conversation.objects.create(product=self.product, buyer=self.reporter)
        self.client.force_login(self.admin)
        row = self.client.get(reverse('moderation:admin-report-list')).json()[0]
        self.assertEqual(row['conversation_id'], conv.id)

    def test_the_queue_can_be_narrowed_to_open_reports(self):
        self.report.resolve(Report.Status.DISMISSED)
        self.client.force_login(self.admin)

        url = reverse('moderation:admin-report-list')
        self.assertEqual(len(self.client.get(f'{url}?status=open').json()), 0)
        self.assertEqual(len(self.client.get(f'{url}?status=dismissed').json()), 1)

    def test_dismissing_leaves_the_listing_alone(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'dismissed', 'note': 'Looks fine.'},
            content_type='application/json',
        )
        self.report.refresh_from_db()
        self.product.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.report.status, 'dismissed')
        self.assertEqual(self.report.resolution_note, 'Looks fine.')
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)

    def test_upholding_can_take_the_listing_down(self):
        self.client.force_login(self.admin)
        self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'note': 'Prohibited.', 'take_down': True},
            content_type='application/json',
        )
        self.product.refresh_from_db()
        self.seller.refresh_from_db()

        self.assertTrue(self.product.is_deleted)
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)
        self.assertTrue(self.seller.is_active)

    def test_resolving_one_report_batch_resolves_all_open_reports_for_the_product(self):
        other_reporter = make_user('other_reporter')
        second_report = Report.objects.create(
            reporter=other_reporter,
            product=self.product,
            reason=Report.Reason.PROHIBITED,
            detail='Second report on same product.',
        )
        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'note': 'Taken down.', 'take_down': True},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        second_report.refresh_from_db()
        self.assertEqual(self.report.status, 'upheld')
        self.assertEqual(second_report.status, 'upheld')
        self.assertEqual(
            second_report.resolution_note,
            f'Taken down. (Batch-resolved: listing was taken down via ticket #{self.report.pk})'
        )
        self.assertIsNotNone(second_report.resolved_at)

    def test_dismissing_one_report_does_not_close_other_open_reports_for_the_product(self):
        other_reporter = make_user('other_reporter_2')
        second_report = Report.objects.create(
            reporter=other_reporter,
            product=self.product,
            reason=Report.Reason.PROHIBITED,
            detail='Second report on same product.',
        )
        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'dismissed', 'note': 'Not a scam.', 'take_down': False},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        second_report.refresh_from_db()
        self.assertEqual(self.report.status, 'dismissed')
        self.assertEqual(second_report.status, 'open')

    def test_batch_resolution_note_when_base_note_is_empty(self):
        other_reporter = make_user('other_reporter_empty_note')
        second_report = Report.objects.create(
            reporter=other_reporter,
            product=self.product,
            reason=Report.Reason.SCAM,
        )
        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'take_down': True},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        second_report.refresh_from_db()
        self.assertEqual(second_report.status, 'upheld')
        self.assertEqual(
            second_report.resolution_note,
            f'(Batch-resolved: listing was taken down via ticket #{self.report.pk})'
        )

    def test_cannot_resolve_ticket_if_already_closed_by_batch_resolution(self):
        other_reporter = make_user('other_reporter_conflict')
        second_report = Report.objects.create(
            reporter=other_reporter,
            product=self.product,
            reason=Report.Reason.PROHIBITED,
        )
        self.client.force_login(self.admin)
        # Admin resolves first report with take_down, which closes second_report
        self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'take_down': True},
            content_type='application/json',
        )
        # Trying to resolve second_report now returns 409 Conflict
        second_url = reverse('moderation:admin-report-resolve', args=[second_report.id])
        response = self.client.post(
            second_url,
            {'status': 'dismissed', 'take_down': False},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 409)

    def test_upholding_can_suspend_the_seller(self):
        self.client.force_login(self.admin)
        self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'suspend_seller': True},
            content_type='application/json',
        )
        self.seller.refresh_from_db()

        self.assertFalse(self.seller.is_active)
        self.assertFalse(self.seller.can_trade)

    def test_a_dismissal_cannot_punish_anyone(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'dismissed', 'take_down': True},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)

    def test_a_closed_report_cannot_be_resolved_again(self):
        self.client.force_login(self.admin)
        body = {'status': 'dismissed'}
        self.client.post(self.resolve_url(), body, content_type='application/json')
        again = self.client.post(
            self.resolve_url(), body, content_type='application/json'
        )
        self.assertEqual(again.status_code, 409)

    def test_the_outcome_reaches_the_person_who_reported(self):
        self.client.force_login(self.admin)
        self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'note': 'Listing removed.'},
            content_type='application/json',
        )
        self.client.force_login(self.reporter)

        row = self.client.get(reverse('moderation:report-list')).json()[0]
        self.assertEqual(row['status_label'], 'Upheld')
        self.assertEqual(row['resolution_note'], 'Listing removed.')

    def test_resolving_ticket_notifies_both_seller_and_reporter(self):
        self.client.force_login(self.admin)
        self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'note': 'Listing removed.', 'take_down': True},
            content_type='application/json',
        )
        rep_note = Notification.objects.filter(user=self.reporter).latest('created_at')
        self.assertEqual(rep_note.kind, Notification.Kind.TICKET_RESOLVED)
        self.assertIn('Report resolved', rep_note.title)
        self.assertIn('Listing removed.', rep_note.body)

        seller_note = Notification.objects.filter(user=self.seller).latest('created_at')
        self.assertEqual(seller_note.kind, Notification.Kind.TICKET_RESOLVED)
        self.assertIn('Listing removed', seller_note.title)

    def test_batch_resolution_notifies_all_reporters_and_seller(self):
        other_reporter = make_user('other_batch_rep')
        second_report = Report.objects.create(
            reporter=other_reporter,
            product=self.product,
            reason=Report.Reason.PROHIBITED,
        )
        self.client.force_login(self.admin)
        self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'note': 'Violation confirmed.', 'take_down': True},
            content_type='application/json',
        )
        self.assertTrue(Notification.objects.filter(user=self.reporter, kind=Notification.Kind.TICKET_RESOLVED).exists())
        self.assertTrue(Notification.objects.filter(user=other_reporter, kind=Notification.Kind.TICKET_RESOLVED).exists())
        self.assertTrue(Notification.objects.filter(user=self.seller, kind=Notification.Kind.TICKET_RESOLVED).exists())

    def test_direct_take_down_batch_resolves_open_reports_and_notifies(self):
        self.client.force_login(self.admin)
        take_down_url = reverse('moderation:admin-listing-take-down', args=[self.product.id])
        response = self.client.post(take_down_url)
        self.assertEqual(response.status_code, 200)

        self.report.refresh_from_db()
        self.assertEqual(self.report.status, 'upheld')
        self.assertIn('taken down by administrator', self.report.resolution_note.lower())

        self.assertTrue(Notification.objects.filter(user=self.reporter, kind=Notification.Kind.TICKET_RESOLVED).exists())
        self.assertTrue(Notification.objects.filter(user=self.seller, kind=Notification.Kind.TICKET_RESOLVED).exists())

    def test_direct_take_down_conflict_when_already_taken_down(self):
        self.client.force_login(self.admin)
        take_down_url = reverse('moderation:admin-listing-take-down', args=[self.product.id])
        self.client.post(take_down_url)
        response = self.client.post(take_down_url)
        self.assertEqual(response.status_code, 409)

    def test_taking_down_sold_product_marks_high_risk_and_notifies_buyer(self):
        buyer = make_user('sold_buyer')
        self.product.status = Product.Status.SOLD
        self.product.save()

        Order.objects.create(
            product=self.product,
            buyer=buyer,
            seller=self.seller,
            price=Decimal('20.00'),
            status=Order.Status.PAID,
            expires_at=timezone.now(),
        )

        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'take_down': True},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)

        self.product.refresh_from_db()
        self.assertFalse(self.product.is_deleted)

        buyer_note = Notification.objects.filter(user=buyer).latest('created_at')
        self.assertEqual(buyer_note.kind, 'high_risk_listing')
        self.assertIn('Important notice', buyer_note.title)

    def test_seller_deletes_product_before_admin_resolves_ticket(self):
        self.client.force_login(self.seller)
        del_response = self.client.delete(reverse('catalog:product-detail', args=[self.product.id]))
        self.assertEqual(del_response.status_code, 204)

        self.product.refresh_from_db()
        self.assertTrue(self.product.is_deleted)

        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'take_down': True},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, 'upheld')
        self.assertTrue(Notification.objects.filter(user=self.reporter, kind=Notification.Kind.TICKET_RESOLVED).exists())


class AdminRefundTests(AdminSetup):
    def setUp(self):
        super().setUp()
        # Item: $90, Delivery: $10 -> Total order worth: $100
        self.product.price = Decimal('90.00')
        self.product.status = Product.Status.SOLD
        self.product.save()
        self.order = Order.objects.create(
            product=self.product,
            buyer=self.reporter,
            seller=self.seller,
            price=Decimal('90.00'),
            delivery_fee=Decimal('10.00'),
            status=Order.Status.PAID,
            expires_at=timezone.now(),
        )
        self.reporter.balance = Decimal('0.00')
        self.reporter.save(update_fields=['balance'])
        self.seller.balance = Decimal('0.00')
        self.seller.save(update_fields=['balance'])

    def resolve_url(self):
        return reverse('moderation:admin-report-resolve', args=[self.report.id])

    def test_refund_requires_upheld_status(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'dismissed', 'refund_amount': '50.00'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)

    def test_refund_amount_must_be_positive(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'refund_amount': '0.00'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)

    def test_refund_cannot_exceed_order_total(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'refund_amount': '100.01'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('Refund amount must be between', response.json()['detail'])

    def test_partial_refund_math_and_seller_payout(self):
        # Admin decides to refund $50 out of 100:
        # Service fees are not refunded:
        # Buyer gets $50.00
        # Seller gets $100 - $50 = $50.00
        # Order status becomes COMPLETED
        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'refund_amount': '50.00'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)

        self.reporter.refresh_from_db()
        self.seller.refresh_from_db()
        self.order.refresh_from_db()
        self.report.refresh_from_db()

        self.assertEqual(self.reporter.balance, Decimal('50.00'))
        self.assertEqual(self.seller.balance, Decimal('50.00'))
        self.assertEqual(self.order.status, Order.Status.COMPLETED)
        self.assertEqual(self.report.status, 'upheld')

        buyer_tx = Transaction.objects.filter(user=self.reporter, type=Transaction.TransactionType.REFUND).first()
        self.assertIsNotNone(buyer_tx)
        self.assertEqual(buyer_tx.amount, Decimal('50.00'))

        seller_tx = Transaction.objects.filter(user=self.seller, type=Transaction.TransactionType.EARNING).first()
        self.assertIsNotNone(seller_tx)
        self.assertEqual(seller_tx.amount, Decimal('50.00'))

        self.assertTrue(Notification.objects.filter(user=self.reporter, kind=Notification.Kind.TICKET_RESOLVED).exists())
        self.assertTrue(Notification.objects.filter(user=self.seller, kind=Notification.Kind.ORDER_PLACED).exists())

        # The amount is visible even though a partial refund completes the order.
        # Other refund ledger entries must not inflate this order's refund.
        Transaction.objects.create(
            user=self.reporter, amount=Decimal('12.00'), type='refund',
            description=f'Refund for order {self.order.number}2 (Another item)',
        )
        Transaction.objects.create(
            user=self.seller, amount=Decimal('7.00'), type='refund',
            description=f'Refund for order {self.order.number} ({self.product.title})',
        )
        for viewer in (self.reporter, self.seller):
            self.client.force_login(viewer)
            detail = self.client.get(reverse('orders:order-detail', args=[self.order.number]))
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(detail.json()['refunded_amount'], '50.00')

    def test_full_refund_math_and_order_status(self):
        # Admin decides full refund of $100:
        # Service fees are not refunded:
        # Buyer gets $100.00
        # Seller gets $0.00
        # Order status becomes REFUNDED
        self.client.force_login(self.admin)
        response = self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'refund_amount': '100.00'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)

        self.reporter.refresh_from_db()
        self.seller.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(self.reporter.balance, Decimal('100.00'))
        self.assertEqual(self.seller.balance, Decimal('0.00'))
        self.assertEqual(self.order.status, Order.Status.REFUNDED)

        # No earning transaction for seller since remainder is 0
        self.assertFalse(Transaction.objects.filter(user=self.seller, type=Transaction.TransactionType.EARNING).exists())

        self.client.force_login(self.reporter)
        detail = self.client.get(reverse('orders:order-detail', args=[self.order.number]))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()['refunded_amount'], '100.00')

    def test_admin_queue_serializer_includes_order_details(self):
        self.client.force_login(self.admin)
        url = reverse('moderation:admin-report-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        report_data = next((r for r in data if r['id'] == self.report.id), None)
        self.assertIsNotNone(report_data)
        self.assertIsNotNone(report_data['order'])
        self.assertEqual(report_data['order']['number'], self.order.number)
        self.assertEqual(report_data['order']['price'], '90.00')
        self.assertEqual(report_data['order']['delivery_fee'], '10.00')
        self.assertEqual(report_data['order']['total'], '100.00')
        self.assertEqual(report_data['order']['status'], 'paid')
        self.assertEqual(report_data['order']['buyer']['username'], self.reporter.username)


class AdminUserTests(AdminSetup):
    def test_members_can_be_searched(self):
        self.client.force_login(self.admin)
        url = reverse('moderation:admin-user-list')

        self.assertEqual(len(self.client.get(f'{url}?q=reporter').json()), 1)
        self.assertEqual(len(self.client.get(f'{url}?q=nobody').json()), 0)

    def test_suspending_and_restoring_a_member(self):
        self.client.force_login(self.admin)
        suspend = reverse('moderation:admin-user-suspend', args=[self.seller.id])
        restore = reverse('moderation:admin-user-restore', args=[self.seller.id])

        self.client.post(suspend)
        self.seller.refresh_from_db()
        self.assertFalse(self.seller.is_active)

        self.client.post(restore)
        self.seller.refresh_from_db()
        self.assertTrue(self.seller.is_active)

    def test_an_administrator_cannot_suspend_themselves(self):
        self.client.force_login(self.admin)
        url = reverse('moderation:admin-user-suspend', args=[self.admin.id])
        self.assertEqual(self.client.post(url).status_code, 409)

    def test_administrators_cannot_be_suspended(self):
        other = make_user('secondmod')
        other.is_staff = True
        other.save(update_fields=['is_staff'])
        self.client.force_login(self.admin)

        url = reverse('moderation:admin-user-suspend', args=[other.id])
        self.assertEqual(self.client.post(url).status_code, 409)

    def test_the_listing_count_is_reported(self):
        self.client.force_login(self.admin)
        rows = self.client.get(reverse('moderation:admin-user-list')).json()
        seller = next(r for r in rows if r['username'] == 'reported')
        self.assertEqual(seller['listing_count'], 1)


class AdminListingTests(AdminSetup):
    def test_flagged_listings_can_be_isolated(self):
        self.client.force_login(self.admin)
        url = reverse('moderation:admin-listing-list')

        rows = self.client.get(f'{url}?flagged=1').json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['open_reports'], 1)

    def test_taking_a_listing_down(self):
        self.client.force_login(self.admin)
        url = reverse('moderation:admin-listing-take-down', args=[self.product.id])

        self.assertEqual(self.client.post(url).status_code, 200)
        self.product.refresh_from_db()
        self.assertTrue(self.product.is_deleted)
        self.assertIsNotNone(self.product.deleted_at)

    def test_taking_the_same_listing_down_twice(self):
        self.client.force_login(self.admin)
        url = reverse('moderation:admin-listing-take-down', args=[self.product.id])
        self.client.post(url)
        self.assertEqual(self.client.post(url).status_code, 409)


class TakeDownSemanticsTests(AdminSetup):
    def take_down(self):
        self.client.force_login(self.admin)
        return self.client.post(
            reverse('moderation:admin-listing-take-down', args=[self.product.id])
        )

    def test_a_take_down_is_not_counted_as_a_sale(self):
        self.take_down()
        self.seller.refresh_from_db()

        sold = Product.objects.filter(
            seller=self.seller, status=Product.Status.SOLD
        ).count()
        self.assertEqual(sold, 0)

    def test_a_take_down_does_not_tell_savers_it_was_sold(self):
        from accounts.models import Notification
        from catalog.models import SavedProduct

        watcher = make_user('watcher')
        SavedProduct.objects.create(user=watcher, product=self.product)
        self.take_down()

        titles = list(
            Notification.objects.filter(user=watcher).values_list(
                'title', flat=True
            )
        )
        self.assertNotIn(f'{self.product.title} was sold', titles)

    def test_a_removed_listing_leaves_the_public_market(self):
        self.take_down()
        self.client.force_login(make_user('shopper'))

        body = self.client.get(reverse('catalog:product-list')).json()
        self.assertNotIn(self.product.id, [r['id'] for r in body['results']])

    def test_a_removed_listing_stays_visible_to_administrators(self):
        self.take_down()

        rows = self.client.get(reverse('moderation:admin-listing-list')).json()
        found = [r for r in rows if r['id'] == self.product.id]
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0]['is_deleted'])

    def test_removed_listings_can_be_isolated(self):
        self.take_down()
        url = reverse('moderation:admin-listing-list')

        rows = self.client.get(f'{url}?removed=1').json()
        self.assertEqual([r['id'] for r in rows], [self.product.id])

    def test_a_take_down_can_be_undone(self):
        self.take_down()
        url = reverse('moderation:admin-listing-restore', args=[self.product.id])

        self.assertEqual(self.client.post(url).status_code, 200)
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_deleted)
        self.assertIsNone(self.product.deleted_at)

    def test_restoring_a_live_listing_is_rejected(self):
        self.client.force_login(self.admin)
        url = reverse('moderation:admin-listing-restore', args=[self.product.id])
        self.assertEqual(self.client.post(url).status_code, 409)

    def test_only_administrators_can_take_a_listing_down(self):
        self.client.force_login(self.seller)
        response = self.client.post(
            reverse('moderation:admin-listing-take-down', args=[self.product.id])
        )
        self.assertEqual(response.status_code, 403)


class AdminOverviewTests(AdminSetup):
    def overview_url(self):
        return reverse('moderation:admin-overview')

    def test_shoppers_are_turned_away(self):
        self.client.force_login(self.reporter)
        self.assertEqual(self.client.get(self.overview_url()).status_code, 403)

    def test_signed_out_visitors_are_turned_away(self):
        self.assertEqual(self.client.get(self.overview_url()).status_code, 403)

    def test_the_headline_counts_line_up(self):
        self.client.force_login(self.admin)
        body = self.client.get(self.overview_url()).json()

        self.assertEqual(body['members']['total'], User.objects.count())
        self.assertEqual(body['listings']['total'], Product.objects.count())
        self.assertEqual(body['reports']['total'], Report.objects.count())

    def test_a_removed_listing_moves_out_of_the_live_count(self):
        self.client.force_login(self.admin)
        before = self.client.get(self.overview_url()).json()['listings']
        self.product.take_down()
        after = self.client.get(self.overview_url()).json()['listings']

        self.assertEqual(after['total'], before['total'] - 1)
        self.assertEqual(after['removed'], before['removed'] + 1)

    def test_a_seller_deletion_is_not_counted_as_a_take_down(self):
        self.client.force_login(self.admin)
        before = self.client.get(self.overview_url()).json()['listings']
        self.product.soft_delete()
        after = self.client.get(self.overview_url()).json()['listings']

        self.assertEqual(after['total'], before['total'] - 1)
        self.assertEqual(after['removed'], before['removed'])
        self.assertEqual(after['deleted_by_seller'], before['deleted_by_seller'] + 1)

    def test_flagged_counts_listings_not_reports(self):
        Report.objects.create(
            reporter=make_user('second'), product=self.product,
            reason=Report.Reason.SCAM,
        )
        self.client.force_login(self.admin)
        body = self.client.get(self.overview_url()).json()

        self.assertEqual(body['listings']['flagged'], 1)
        self.assertGreater(body['reports']['open'], 1)

    def test_settled_value_only_counts_paid_orders(self):
        from orders.models import Order

        order = Order.place(self.reporter, self.product.id)
        self.client.force_login(self.admin)
        pending = self.client.get(self.overview_url()).json()['orders']
        self.assertEqual(float(pending['settled_value']), 0)

        order.mark_paid()
        settled = self.client.get(self.overview_url()).json()['orders']
        self.assertEqual(float(settled['settled_value']), float(self.product.price))
        self.assertEqual(settled['paid'], 1)

    def test_the_activity_window_is_a_full_fortnight(self):
        self.client.force_login(self.admin)
        days = self.client.get(self.overview_url()).json()['activity']

        self.assertEqual(len(days), 14)
        self.assertEqual(sorted(d['date'] for d in days), [d['date'] for d in days])
        self.assertEqual(sum(d['listed'] for d in days), 1)

    def test_the_overview_does_not_scale_with_the_data(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        self.client.force_login(self.admin)
        with CaptureQueriesContext(connection) as first:
            self.client.get(self.overview_url())

        for step in range(8):
            Product.objects.create(
                seller=self.seller, category=self.category,
                title=f'Extra {step}', description='x', price=9, condition='good',
            )
        with CaptureQueriesContext(connection) as second:
            self.client.get(self.overview_url())

        self.assertEqual(len(second), len(first))


class TakeDownWithALiveOrderTests(AdminSetup):
    def resolve_url(self):
        return reverse('moderation:admin-report-resolve', args=[self.report.id])

    def setUp(self):
        super().setUp()
        from orders.models import Order

        self.buyer = make_user('holder')
        self.order = Order.place(self.buyer, self.product.id)

    def take_down(self):
        self.client.force_login(self.admin)
        return self.client.post(
            reverse('moderation:admin-listing-take-down', args=[self.product.id])
        )

    def test_the_listing_still_comes_down(self):
        self.assertEqual(self.take_down().status_code, 200)
        self.product.refresh_from_db()
        self.assertTrue(self.product.is_deleted)

    def test_the_buyer_is_released_from_their_reservation(self):
        from orders.models import Order

        self.take_down()
        self.order.refresh_from_db()

        self.assertEqual(self.order.status, Order.Status.CANCELLED)
        self.assertIsNotNone(self.order.closed_at)

    def test_the_buyer_is_told_why(self):
        from accounts.models import Notification

        self.take_down()
        note = Notification.objects.filter(user=self.buyer).latest('created_at')

        self.assertIn(self.order.number, note.title)
        self.assertIn('removed this listing', note.body)

    def test_the_hold_no_longer_eats_the_buyers_quota(self):
        from orders.models import Order

        self.take_down()
        held = Order.objects.filter(
            buyer=self.buyer, status=Order.Status.PENDING
        ).count()
        self.assertEqual(held, 0)

    def test_paying_afterwards_fails_cleanly_instead_of_crashing(self):
        from orders.models import Order, ReservationError

        self.client.force_login(self.admin)
        Order.objects.filter(pk=self.order.pk).update(status=Order.Status.PENDING)
        self.product.soft_delete()
        self.order.refresh_from_db()

        with self.assertRaises(ReservationError):
            self.order.mark_paid()

    def test_a_listing_with_no_order_is_untouched_otherwise(self):
        from orders.models import Order

        self.order.cancel(self.buyer)
        before = Order.objects.filter(product=self.product).count()
        self.take_down()

        self.assertEqual(Order.objects.filter(product=self.product).count(), before)

    def test_restoring_puts_the_listing_back_on_the_market(self):
        from catalog.models import Product

        self.take_down()
        self.client.post(
            reverse('moderation:admin-listing-restore', args=[self.product.id])
        )
        self.product.refresh_from_db()

        self.assertFalse(self.product.is_deleted)
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)

    def test_upholding_a_report_releases_the_hold_too(self):
        from orders.models import Order

        self.client.force_login(self.admin)
        self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'take_down': True},
            content_type='application/json',
        )
        self.order.refresh_from_db()

        self.assertEqual(self.order.status, Order.Status.CANCELLED)


class ResolveIsAllOrNothingTests(AdminSetup):
    def resolve_url(self):
        return reverse('moderation:admin-report-resolve', args=[self.report.id])

    def test_a_refused_suspension_leaves_the_listing_up(self):
        self.seller.is_staff = True
        self.seller.save(update_fields=['is_staff'])
        self.client.force_login(self.admin)

        response = self.client.post(
            self.resolve_url(),
            {'status': 'upheld', 'take_down': True, 'suspend_seller': True},
            content_type='application/json',
        )
        self.product.refresh_from_db()
        self.report.refresh_from_db()

        self.assertEqual(response.status_code, 409)
        self.assertFalse(self.product.is_deleted)
        self.assertTrue(self.report.is_open)


class ListingLookupTests(AdminSetup):
    def setUp(self):
        super().setUp()
        from catalog.models import Product

        self.other = make_user('elsewhere')
        Product.objects.create(
            seller=self.other, category=self.category, title='Unrelated lamp',
            description='x', price=5, condition='good',
        )
        self.url = reverse('moderation:admin-listing-list')
        self.client.force_login(self.admin)

    def titles(self, query=''):
        return [r['title'] for r in self.client.get(f'{self.url}{query}').json()]

    def test_a_seller_filter_narrows_to_that_persons_listings(self):
        rows = self.titles(f'?seller={self.seller.username}')
        self.assertEqual(rows, ['Dodgy textbook'])

    def test_the_seller_filter_ignores_capitalisation(self):
        rows = self.titles(f'?seller={self.seller.username.upper()}')
        self.assertEqual(rows, ['Dodgy textbook'])

    def test_searching_a_handle_finds_their_listings(self):
        self.assertIn('Unrelated lamp', self.titles('?q=elsewhere'))

    def test_searching_still_matches_titles(self):
        self.assertEqual(self.titles('?q=lamp'), ['Unrelated lamp'])

    def test_a_seller_filter_still_shows_listings_taken_down(self):
        self.product.soft_delete()
        rows = self.titles(f'?seller={self.seller.username}')
        self.assertEqual(rows, ['Dodgy textbook'])

    def test_an_unknown_seller_returns_nothing(self):
        self.assertEqual(self.titles('?seller=nobody'), [])


class DismissKeepsItsPromiseTests(AdminSetup):
    def resolve_url(self):
        return reverse('moderation:admin-report-resolve', args=[self.report.id])

    def send(self, **extra):
        self.client.force_login(self.admin)
        body = {'status': 'dismissed'}
        body.update(extra)
        return self.client.post(
            self.resolve_url(), body, content_type='application/json'
        )

    def test_dismissing_with_a_take_down_ticked_is_refused(self):
        response = self.send(take_down=True)

        self.assertEqual(response.status_code, 400)
        self.assertIn('upheld', str(response.json()).lower())

    def test_the_refusal_leaves_everything_alone(self):
        self.send(take_down=True, suspend_seller=True)
        self.product.refresh_from_db()
        self.seller.refresh_from_db()
        self.report.refresh_from_db()

        self.assertFalse(self.product.is_deleted)
        self.assertTrue(self.seller.is_active)
        self.assertTrue(self.report.is_open)

    def test_a_plain_dismissal_still_works(self):
        response = self.send(note='Nothing wrong with it.')
        self.report.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.report.status, Report.Status.DISMISSED)


class ListingManagementFilterTests(AdminSetup):
    def setUp(self):
        super().setUp()
        tech = Category.objects.get_or_create(name='Electronics')[0]
        self.lamp = Product.objects.create(
            seller=self.seller, category=tech, title='Desk lamp',
            description='x', price=Decimal('15.00'), condition='good',
        )
        self.phone = Product.objects.create(
            seller=self.seller, category=tech, title='Old phone',
            description='x', price=Decimal('120.00'), condition='fair',
            status=Product.Status.SOLD,
        )
        self.url = reverse('moderation:admin-listing-list')
        self.client.force_login(self.admin)

    def titles(self, query=''):
        return [r['title'] for r in self.client.get(f'{self.url}{query}').json()]

    def test_a_category_narrows_the_list(self):
        rows = self.titles('?category=electronics')
        self.assertCountEqual(rows, ['Desk lamp', 'Old phone'])

    def test_several_categories_combine(self):
        rows = self.titles('?category=electronics,books')
        self.assertCountEqual(rows, ['Desk lamp', 'Old phone', 'Dodgy textbook'])

    def test_a_status_narrows_to_live_listings_in_that_state(self):
        self.assertEqual(self.titles('?status=sold'), ['Old phone'])

    def test_available_leaves_out_listings_taken_down(self):
        self.lamp.soft_delete()
        rows = self.titles('?status=available')

        self.assertNotIn('Desk lamp', rows)
        self.assertIn('Dodgy textbook', rows)

    def test_the_taken_down_status_isolates_removed_listings(self):
        self.lamp.take_down()
        self.phone.soft_delete()
        self.assertEqual(self.titles('?status=removed'), ['Desk lamp'])

    def test_the_deleted_status_isolates_listings_their_sellers_removed(self):
        self.lamp.take_down()
        self.phone.soft_delete()
        self.assertEqual(self.titles('?status=deleted'), ['Old phone'])

    def test_an_unknown_status_is_ignored(self):
        self.assertEqual(len(self.titles('?status=nonsense')), 3)

    def test_sorting_by_price(self):
        high = self.titles('?sort=price_high')
        low = self.titles('?sort=price_low')

        self.assertEqual(high[0], 'Old phone')
        self.assertEqual(low[0], 'Desk lamp')

    def test_sorting_by_reports_puts_the_reported_listing_first(self):
        self.assertEqual(self.titles('?sort=reported')[0], 'Dodgy textbook')

    def test_newest_is_the_default_order(self):
        self.assertEqual(self.titles(), self.titles('?sort=newest'))
        self.assertEqual(self.titles()[0], 'Old phone')

    def test_filters_stack(self):
        rows = self.titles('?category=electronics&status=available&sort=price_low')
        self.assertEqual(rows, ['Desk lamp'])


class SoldListingTakeDownTests(AdminSetup):
    def setUp(self):
        super().setUp()
        self.buyer = make_user('purchaser')
        self.order = Order.place(self.buyer, self.product.id)
        self.order.mark_paid()
        self.product.refresh_from_db()
        self.client.force_login(self.admin)

    def take_down(self):
        return self.client.post(
            reverse('moderation:admin-listing-take-down', args=[self.product.id])
        )

    def warnings(self):
        return Notification.objects.filter(
            user=self.buyer, kind=Notification.Kind.HIGH_RISK_LISTING
        )

    def test_a_sold_listing_stays_listed_and_is_marked_high_risk(self):
        self.assertEqual(self.take_down().status_code, 200)
        self.product.refresh_from_db()

        self.assertFalse(self.product.is_deleted)
        self.assertEqual(self.product.status, Product.Status.SOLD)
        self.assertIsNotNone(self.product.high_risk_at)

    def test_the_buyer_is_warned_and_pointed_at_their_order(self):
        self.take_down()
        warning = self.warnings().get()

        self.assertIn(self.order.number, warning.body)
        self.assertIn('report', warning.body.lower())

    def test_a_second_take_down_neither_succeeds_nor_warns_again(self):
        self.take_down()
        again = self.take_down()

        self.assertEqual(again.status_code, 409)
        self.assertIn('high risk', again.json()['detail'])
        self.assertEqual(self.warnings().count(), 1)

    def test_nobody_is_told_the_listing_was_removed(self):
        self.take_down()
        self.report.refresh_from_db()
        seller_note = Notification.objects.filter(user=self.seller).latest('id')

        self.assertNotIn('taken down', self.report.resolution_note.lower())
        self.assertIn('high risk', self.report.resolution_note)
        self.assertIn('high risk', seller_note.title)
        self.assertNotIn('removed', seller_note.title.lower())

    def test_upholding_a_ticket_on_a_sold_listing_marks_it_high_risk(self):
        self.client.post(
            reverse('moderation:admin-report-resolve', args=[self.report.id]),
            {'status': 'upheld', 'take_down': True},
            content_type='application/json',
        )
        self.product.refresh_from_db()
        seller_note = Notification.objects.filter(user=self.seller).latest('id')
        reporter_note = Notification.objects.filter(user=self.reporter).latest('id')

        self.assertFalse(self.product.is_deleted)
        self.assertIsNotNone(self.product.high_risk_at)
        self.assertIn('high risk', seller_note.title)
        self.assertIn('high risk', reporter_note.body)

    def test_the_buyers_own_ticket_is_linked_to_their_order(self):
        self.take_down()
        self.client.force_login(self.buyer)
        self.client.post(
            reverse('moderation:report-list'),
            {'product_id': self.product.id, 'reason': 'scam', 'detail': 'Fake.'},
            content_type='application/json',
        )
        self.client.force_login(self.admin)
        rows = self.client.get(
            reverse('moderation:admin-report-list') + '?status=open'
        ).json()

        mine = [r for r in rows if r['reporter']['username'] == 'purchaser']
        self.assertEqual(mine[0]['reporter_order'], self.order.number)

    def test_a_stranger_ticket_carries_no_order(self):
        rows = self.client.get(reverse('moderation:admin-report-list')).json()
        self.assertIsNone(rows[0]['reporter_order'])


class SellerDeletedFirstTests(AdminSetup):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.seller)
        self.client.delete(reverse('catalog:product-detail', args=[self.product.id]))
        self.product.refresh_from_db()
        self.client.force_login(self.admin)

    def test_the_deletion_is_recorded_as_the_sellers(self):
        self.assertTrue(self.product.is_deleted)
        self.assertEqual(self.product.removed_by, Product.RemovedBy.SELLER)

    def test_its_ticket_stays_open_for_a_decision(self):
        self.report.refresh_from_db()
        self.assertTrue(self.report.is_open)

    def test_an_administrator_cannot_bring_it_back(self):
        response = self.client.post(
            reverse('moderation:admin-listing-restore', args=[self.product.id])
        )
        self.product.refresh_from_db()

        self.assertEqual(response.status_code, 409)
        self.assertIn('seller deleted', response.json()['detail'])
        self.assertTrue(self.product.is_deleted)

    def test_taking_it_down_says_the_seller_already_deleted_it(self):
        response = self.client.post(
            reverse('moderation:admin-listing-take-down', args=[self.product.id])
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn('seller already deleted', response.json()['detail'])

    def test_upholding_its_ticket_keeps_it_the_sellers_deletion(self):
        response = self.client.post(
            reverse('moderation:admin-report-resolve', args=[self.report.id]),
            {'status': 'upheld', 'take_down': True},
            content_type='application/json',
        )
        self.product.refresh_from_db()
        seller_note = Notification.objects.filter(user=self.seller).latest('id')
        reporter_note = Notification.objects.filter(user=self.reporter).latest('id')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.product.removed_by, Product.RemovedBy.SELLER)
        self.assertNotIn('removed', seller_note.title.lower())
        self.assertIn('seller had already deleted', reporter_note.body)

    def test_a_listing_taken_down_by_an_administrator_can_still_be_restored(self):
        other = Product.objects.create(
            seller=self.seller, category=self.category, title='Another',
            description='x', price=Decimal('5.00'), condition='good',
        )
        other.take_down()
        response = self.client.post(
            reverse('moderation:admin-listing-restore', args=[other.id])
        )
        other.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertFalse(other.is_deleted)
        self.assertEqual(other.removed_by, '')


class TicketOutcomeNotificationTests(AdminSetup):
    def decide(self, **body):
        self.client.force_login(self.admin)
        return self.client.post(
            reverse('moderation:admin-report-resolve', args=[self.report.id]),
            body,
            content_type='application/json',
        )

    def test_a_dismissal_reaches_both_reporter_and_seller(self):
        self.decide(status='dismissed', note='Looks fine.')

        self.assertEqual(Notification.objects.filter(user=self.reporter).count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.seller).count(), 1)

    def test_the_seller_is_never_sent_to_the_reporters_page(self):
        self.decide(status='dismissed')
        seller_note = Notification.objects.filter(user=self.seller).get()

        self.assertFalse(seller_note.title.lower().startswith('report'))

    def test_marking_under_review_is_not_treated_as_a_decision(self):
        self.decide(status='reviewing')
        self.report.refresh_from_db()

        self.assertTrue(self.report.is_open)
        self.assertIsNone(self.report.resolved_at)
        self.assertEqual(Notification.objects.filter(user=self.seller).count(), 0)
        reporter_note = Notification.objects.filter(user=self.reporter).get()
        self.assertIn('under review', reporter_note.title)


class SimultaneousTakeDownTests(TransactionTestCase):
    def setUp(self):
        self.seller = make_user('racer')
        self.buyer = make_user('racebuyer')
        self.first = make_user('racerep1')
        self.second = make_user('racerep2')
        self.product = Product.objects.create(
            seller=self.seller, category=Category.objects.create(name='Race'),
            title='Contested', description='x', price=Decimal('20.00'),
            condition='good',
        )
        self.order = Order.place(self.buyer, self.product.id)
        self.ticket = Report.objects.create(
            reporter=self.first, product=self.product, reason='scam'
        )
        Report.objects.create(
            reporter=self.second, product=self.product, reason='misleading'
        )

    def administrator(self, name):
        person = make_user(name)
        person.is_staff = True
        person.save(update_fields=['is_staff'])
        client = Client()
        client.force_login(person)
        return client

    def race(self, *actions):
        barrier = threading.Barrier(len(actions))
        codes = []

        def run(action):
            try:
                barrier.wait()
                codes.append(action().status_code)
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=(a,)) for a in actions]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return sorted(codes)

    def test_a_ticket_and_the_listings_page_take_it_down_exactly_once(self):
        by_ticket = self.administrator('ticketmod')
        by_list = self.administrator('listmod')
        codes = self.race(
            lambda: by_ticket.post(
                reverse('moderation:admin-report-resolve', args=[self.ticket.id]),
                {'status': 'upheld', 'take_down': True},
                content_type='application/json',
            ),
            lambda: by_list.post(
                reverse('moderation:admin-listing-take-down', args=[self.product.id])
            ),
        )
        self.product.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(codes, [200, 409])
        self.assertTrue(self.product.is_deleted)
        self.assertEqual(self.order.status, Order.Status.CANCELLED)
        self.assertEqual(
            Notification.objects.filter(
                user=self.buyer, kind=Notification.Kind.ORDER_CANCELLED
            ).count(),
            1,
        )
        for person in (self.first, self.second):
            self.assertEqual(
                Notification.objects.filter(
                    user=person, kind=Notification.Kind.TICKET_RESOLVED
                ).count(),
                1,
            )
        self.assertEqual(
            Notification.objects.filter(
                user=self.seller, kind=Notification.Kind.TICKET_RESOLVED
            ).count(),
            1,
        )
        self.assertFalse(
            Report.objects.filter(
                product=self.product, status__in=Report.OPEN_STATUSES
            ).exists()
        )

    def test_a_report_filed_during_a_take_down_is_not_left_open(self):
        late = make_user('latecomer')
        reporter = Client()
        reporter.force_login(late)
        moderator = self.administrator('swiftmod')
        self.race(
            lambda: reporter.post(
                reverse('moderation:report-list'),
                {'product_id': self.product.id, 'reason': 'scam'},
                content_type='application/json',
            ),
            lambda: moderator.post(
                reverse('moderation:admin-listing-take-down', args=[self.product.id])
            ),
        )

        self.assertFalse(
            Report.objects.filter(
                product=self.product, status__in=Report.OPEN_STATUSES
            ).exists()
        )


class PeerReviewTests(TestCase):
    def setUp(self):
        self.seller = make_user('reviewseller')
        self.reporter = make_user('reviewreporter')
        self.voter1 = make_user('voter1')
        self.voter2 = make_user('voter2')
        self.voter3 = make_user('voter3')
        self.voter4 = make_user('voter4')
        self.admin = make_user('reviewadmin')
        self.admin.is_staff = True
        self.admin.save(update_fields=['is_staff'])

        self.category = Category.objects.get_or_create(name='Tech')[0]
        self.product = Product.objects.create(
            seller=self.seller,
            category=self.category,
            title='Suspicious Laptop',
            description='Cheap macbook',
            price=Decimal('150.00'),
            condition='good',
        )
        self.report = Report.objects.create(
            reporter=self.reporter,
            product=self.product,
            reason=Report.Reason.SCAM,
            detail='Serial number is fake',
        )
        self.next_url = reverse('moderation:peer-review-next')
        self.vote_url = lambda pk: reverse('moderation:peer-review-vote', args=[pk])

    def test_next_returns_anonymous_ticket_details(self):
        client = Client()
        client.force_login(self.voter1)
        res = client.get(self.next_url)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn('ticket', data)
        ticket = data['ticket']
        self.assertIsNotNone(ticket)
        self.assertEqual(ticket['id'], self.report.id)
        self.assertEqual(ticket['product']['title'], 'Suspicious Laptop')
        self.assertEqual(ticket['reason'], 'scam')
        self.assertEqual(ticket['detail'], 'Serial number is fake')
        self.assertNotIn('reporter', ticket)

    def test_next_excludes_reporter_and_seller(self):
        client = Client()
        client.force_login(self.reporter)
        res = client.get(self.next_url)
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.json()['ticket'])

        client.force_login(self.seller)
        res = client.get(self.next_url)
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.json()['ticket'])

    def test_next_excludes_reports_with_paid_orders(self):
        Order.objects.create(
            number='ORD-PR-1',
            buyer=self.reporter,
            seller=self.seller,
            product=self.product,
            price=Decimal('150.00'),
            expires_at=timezone.now() + timezone.timedelta(hours=1),
            status=Order.Status.PAID,
        )
        client = Client()
        client.force_login(self.voter1)
        res = client.get(self.next_url)
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.json()['ticket'])

    def test_skip_ticket(self):
        client = Client()
        client.force_login(self.voter1)
        res = client.post(
            self.vote_url(self.report.id),
            {'decision': 'skip'},
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json().get('skipped'))

        res_next = client.get(self.next_url)
        self.assertEqual(res_next.status_code, 200)
        self.assertIsNone(res_next.json()['ticket'])

        self.report.refresh_from_db()
        self.assertTrue(self.report.is_open)

    def test_uphold_consensus_takes_down_listing(self):
        c1, c2, c3 = Client(), Client(), Client()
        c1.force_login(self.voter1)
        c2.force_login(self.voter2)
        c3.force_login(self.voter3)

        res1 = c1.post(
            self.vote_url(self.report.id),
            {'decision': 'uphold'},
            content_type='application/json',
        )
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(res1.json()['total_votes'], 1)
        self.assertEqual(res1.json()['same_choice_pct'], 100)
        self.assertFalse(res1.json()['resolved'])

        res2 = c2.post(
            self.vote_url(self.report.id),
            {'decision': 'uphold'},
            content_type='application/json',
        )
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.json()['total_votes'], 2)
        self.assertFalse(res2.json()['resolved'])

        res3 = c3.post(
            self.vote_url(self.report.id),
            {'decision': 'uphold'},
            content_type='application/json',
        )
        self.assertEqual(res3.status_code, 200)
        self.assertEqual(res3.json()['total_votes'], 3)
        self.assertTrue(res3.json()['resolved'])

        self.report.refresh_from_db()
        self.assertEqual(self.report.status, Report.Status.UPHELD)
        self.assertIn('Resolved by peer review: 3/3', self.report.resolution_note)

        self.product.refresh_from_db()
        self.assertTrue(self.product.is_deleted)

        self.assertTrue(
            Notification.objects.filter(
                user=self.reporter, kind=Notification.Kind.TICKET_RESOLVED
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                user=self.seller, kind=Notification.Kind.TICKET_RESOLVED
            ).exists()
        )

    def test_dismiss_consensus_keeps_listing_active(self):
        c1, c2, c3 = Client(), Client(), Client()
        c1.force_login(self.voter1)
        c2.force_login(self.voter2)
        c3.force_login(self.voter3)

        for c in (c1, c2, c3):
            c.post(
                self.vote_url(self.report.id),
                {'decision': 'dismiss'},
                content_type='application/json',
            )

        self.report.refresh_from_db()
        self.assertEqual(self.report.status, Report.Status.DISMISSED)
        self.assertIn('Resolved by peer review: 3/3 votes to dismiss', self.report.resolution_note)

        self.product.refresh_from_db()
        self.assertFalse(self.product.is_deleted)
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)

    def test_inconclusive_vote_escalates_to_admin(self):
        c1, c2, c3, c4 = Client(), Client(), Client(), Client()
        c1.force_login(self.voter1)
        c2.force_login(self.voter2)
        c3.force_login(self.voter3)
        c4.force_login(self.voter4)

        from .views import PeerReviewViewSet
        original_n = PeerReviewViewSet.PEER_REVIEW_VOTES_REQUIRED
        PeerReviewViewSet.PEER_REVIEW_VOTES_REQUIRED = 4
        try:
            c1.post(self.vote_url(self.report.id), {'decision': 'uphold'}, content_type='application/json')
            c2.post(self.vote_url(self.report.id), {'decision': 'uphold'}, content_type='application/json')
            c3.post(self.vote_url(self.report.id), {'decision': 'dismiss'}, content_type='application/json')
            c4.post(self.vote_url(self.report.id), {'decision': 'dismiss'}, content_type='application/json')

            self.report.refresh_from_db()
            self.assertEqual(self.report.status, Report.Status.REVIEWING)
            self.assertIn('Peer review inconclusive', self.report.resolution_note)
        finally:
            PeerReviewViewSet.PEER_REVIEW_VOTES_REQUIRED = original_n

    def test_duplicate_vote_returns_existing_stats(self):
        c1 = Client()
        c1.force_login(self.voter1)
        res1 = c1.post(
            self.vote_url(self.report.id),
            {'decision': 'uphold'},
            content_type='application/json',
        )
        self.assertEqual(res1.status_code, 200)

        res2 = c1.post(
            self.vote_url(self.report.id),
            {'decision': 'uphold'},
            content_type='application/json',
        )
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.json()['total_votes'], 1)
        self.assertEqual(PeerReviewVote.objects.filter(report=self.report).count(), 1)

    def test_vote_on_already_resolved_report_is_handled_silently(self):
        self.report.resolve(Report.Status.DISMISSED, 'Admin reviewed')

        c1 = Client()
        c1.force_login(self.voter1)
        res = c1.post(
            self.vote_url(self.report.id),
            {'decision': 'uphold'},
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, Report.Status.DISMISSED)
        self.assertEqual(self.report.resolution_note, 'Admin reviewed')

    def test_peer_review_includes_anonymized_conversation_messages(self):
        from chat.models import Conversation, Message

        convo = Conversation.objects.create(
            product=self.product,
            buyer=self.reporter,
        )
        Message.objects.create(
            conversation=convo,
            sender=self.reporter,
            type=Message.Type.TEXT,
            text='Is this authentic?',
        )
        Message.objects.create(
            conversation=convo,
            sender=self.seller,
            type=Message.Type.TEXT,
            text='Yes, guaranteed 100% genuine.',
        )
        Message.objects.create(
            conversation=convo,
            sender=self.reporter,
            type=Message.Type.IMAGE,
            text='products/fake_label.png',
        )

        client = Client()
        client.force_login(self.voter1)
        res = client.get(self.next_url)
        self.assertEqual(res.status_code, 200)
        ticket = res.json()['ticket']
        self.assertIsNotNone(ticket)
        convo_data = ticket.get('conversation')
        self.assertIsNotNone(convo_data)
        self.assertEqual(len(convo_data), 3)

        self.assertEqual(convo_data[0]['sender_role'], 'reporter')
        self.assertEqual(convo_data[0]['text'], 'Is this authentic?')

        self.assertEqual(convo_data[1]['sender_role'], 'seller')
        self.assertEqual(convo_data[1]['text'], 'Yes, guaranteed 100% genuine.')

        self.assertEqual(convo_data[2]['sender_role'], 'reporter')
        self.assertEqual(convo_data[2]['type'], 'image')
        self.assertIn('fake_label.png', convo_data[2]['text'])

        for m in convo_data:
            self.assertNotIn('sender', m)
            self.assertNotIn('sender_id', m)
            self.assertNotIn(self.reporter.username, str(m))
            self.assertNotIn(self.seller.username, str(m))

