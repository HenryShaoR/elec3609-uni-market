from decimal import Decimal

from django.db.utils import IntegrityError
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from catalog.models import Category, Product
from orders.models import Order

from .models import Report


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

    def test_a_report_cannot_target_both_a_listing_and_an_order(self):
        buyer = make_user('bothbuyer')
        order = Order.place(buyer, self.product.id)
        with self.assertRaises(IntegrityError):
            Report.objects.create(
                reporter=self.reporter, product=self.product, order=order,
                reason='scam',
            )

    def test_target_returns_whichever_is_set(self):
        report = Report.objects.create(
            reporter=self.reporter, product=self.product, reason='scam'
        )
        self.assertEqual(report.target, self.product)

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


class ReportAdminSiteTests(ReportSetup):
    def setUp(self):
        super().setUp()
        self.moderator = User.objects.create_superuser(
            username='sitemod', email='sitemod@sydney.edu.au', password='Market!2026'
        )
        self.report = Report.objects.create(
            reporter=self.reporter, product=self.product,
            reason=Report.Reason.SCAM, detail='Looks like a scam.',
        )
        self.client.force_login(self.moderator)

    def change_url(self):
        return reverse('admin:moderation_report_change', args=[self.report.id])

    def decide(self, **extra):
        body = {'status': 'upheld', 'resolution_note': 'Taken down.', '_save': 'Save'}
        body.update(extra)
        return self.client.post(self.change_url(), body)

    def test_a_report_can_be_resolved_from_the_admin_site(self):
        self.assertEqual(self.decide().status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, Report.Status.UPHELD)

    def test_a_report_survives_its_listing_being_deleted(self):
        self.product.soft_delete()

        self.assertEqual(self.decide().status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, Report.Status.UPHELD)

    def test_the_deleted_listing_is_still_named_on_the_form(self):
        self.product.soft_delete()

        page = self.client.get(self.change_url())
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'Dodgy textbook')

    def test_a_moderator_cannot_repoint_a_report_at_another_listing(self):
        other = Product.objects.create(
            seller=self.seller, category=self.category, title='Innocent',
            description='Fine', price=Decimal('5.00'), condition='good',
        )

        self.assertEqual(self.decide(product=other.id).status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.product_id, self.product.id)

    def test_a_moderator_cannot_rewrite_who_reported_it(self):
        impostor = make_user('impostor')

        self.assertEqual(self.decide(reporter=impostor.id).status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.reporter_id, self.reporter.id)
