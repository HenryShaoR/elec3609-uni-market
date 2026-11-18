from django.core import mail
from django.db import transaction
from django.db.utils import IntegrityError
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from unittest.mock import patch

from .models import Notification, Rating, User

class SynchronousThread:
    def __init__(self, target, args=(), kwargs=None, *a, **k):
        self.target = target
        self.args = args
        self.kwargs = kwargs or {}

    def start(self):
        self.target(*self.args, **self.kwargs)

VALID = {
    'username': 'oscartest',
    'email': 'oscartest@sydney.edu.au',
    'code': '123456',
    'password': 'Cobalt!Lantern84',
    'confirm_password': 'Cobalt!Lantern84',
}


class RegistrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('accounts:register')

    def post(self, ticket='testticket', **overrides):
        data = {**VALID, **overrides}
        data.pop('email', None)
        data.pop('code', None)
        data['ticket'] = ticket
        if ticket != 'invalidticket':
            cache.set(f"ticket_registration_{ticket}", 'oscartest@sydney.edu.au')
        return self.client.post(self.url, data, content_type='application/json')

    def test_creates_verified_account(self):
        response = self.post()

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username='oscartest')
        self.assertTrue(user.can_trade)
        self.assertTrue(user.check_password(VALID['password']))

    def test_password_is_never_echoed_back(self):
        body = self.post().json()
        self.assertNotIn('password', body['user'])
        self.assertNotIn(VALID['password'], str(body))

    def test_rejects_invalid_ticket(self):
        response = self.post(ticket='invalidticket')
        self.assertEqual(response.status_code, 400)
        self.assertIn('ticket', response.json())

    def test_rejects_duplicate_username_case_insensitively_with_suggestion(self):
        self.post()
        cache.clear()

        response = self.post(username='OscarTest', email='other@sydney.edu.au')

        self.assertEqual(response.status_code, 400)
        self.assertIn('OscarTest01', response.json()['username'][0])

    # Duplicate email and non-educational domain logic moved to OTP sending endpoints

    def test_rejects_mismatched_confirmation(self):
        response = self.post(confirm_password='Relay!2027')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['confirm_password'], ['Passwords do not match.'])

    def test_reports_every_failing_password_rule_at_once(self):
        response = self.post(password='abc123', confirm_password='abc123')

        self.assertEqual(response.status_code, 400)
        messages = ' '.join(response.json()['password'])
        self.assertIn('8 characters', messages)
        self.assertIn('uppercase', messages)
        self.assertIn('special character', messages)

    def test_password_errors_survive_alongside_other_field_errors(self):
        response = self.post(username='a', password='abc123',
                             confirm_password='abc123')

        body = response.json()
        self.assertIn('username', body)
        self.assertIn('password', body)

    # Email formatting logic moved to SendOtpView


@patch('accounts.views.threading.Thread', new=SynchronousThread)
class SendOtpTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('accounts:send-otp')

    def post(self, email, purpose='registration'):
        return self.client.post(self.url, {'email': email, 'purpose': purpose}, content_type='application/json')

    def test_sends_a_six_digit_code_to_an_educational_email(self):
        response = self.post('oscartest@sydney.edu.au')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        record = cache.get('otp_registration_oscartest@sydney.edu.au')
        self.assertIsNotNone(record)
        # The OTP code is hashed, but we can verify email contents
        self.assertIn('code', mail.outbox[0].body)

    def test_rejects_existing_user(self):
        User.objects.create_user(
            username='oscartest', email='oscartest@sydney.edu.au', password='Relay!2026'
        )
        response = self.post('oscartest@sydney.edu.au')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)


class AvailabilityTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user(
            username='oscartest', email='oscartest@sydney.edu.au', password='Relay!2026'
        )
        self.url = reverse('accounts:availability')

    def test_taken_username_reports_a_suggestion(self):
        body = self.client.get(self.url, {'username': 'oscartest'}).json()

        self.assertFalse(body['username']['available'])
        self.assertEqual(body['username']['suggestion'], 'oscartest01')

    def test_free_username_is_available(self):
        body = self.client.get(self.url, {'username': 'brandnew'}).json()

        self.assertTrue(body['username']['available'])
        self.assertNotIn('suggestion', body['username'])

    def test_non_educational_email_is_flagged(self):
        body = self.client.get(self.url, {'email': 'oscar@gmail.com'}).json()

        self.assertFalse(body['email']['educational'])

    def test_endpoint_leaks_nothing_without_query_params(self):
        self.assertEqual(self.client.get(self.url).json(), {})


@override_settings(LOGIN_MAX_ATTEMPTS=3)
class LoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='oscartest', email='oscartest@sydney.edu.au', password='Relay!2026'
        )
        self.url = reverse('accounts:login')

    def post(self, identifier, password):
        return self.client.post(
            self.url,
            {'identifier': identifier, 'password': password},
            content_type='application/json',
        )

    def test_logs_in_with_username(self):
        response = self.post('oscartest', 'Relay!2026')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['user']['username'], 'oscartest')
        self.assertEqual(self.client.session['_auth_user_id'], str(self.user.pk))

    def test_logs_in_with_email_case_insensitively(self):
        response = self.post('OscarTest@Sydney.Edu.Au', 'Relay!2026')

        self.assertEqual(response.status_code, 200)

    def test_wrong_password_is_rejected_and_counts_down(self):
        response = self.post('oscartest', 'Nope!2026')

        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertEqual(body['attempts_remaining'], 2)
        self.assertIn('2 attempts remaining', body['detail'])
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_last_attempt_is_phrased_in_the_singular(self):
        self.post('oscartest', 'Nope!2026')
        response = self.post('oscartest', 'Nope!2026')

        self.assertIn('1 attempt remaining', response.json()['detail'])

    def test_unknown_account_gets_the_same_message_as_a_wrong_password(self):
        unknown = self.post('nobody', 'Nope!2026').json()['detail']
        cache.clear()
        wrong = self.post('oscartest', 'Nope!2026').json()['detail']

        self.assertEqual(unknown, wrong)

    def test_lockout_blocks_even_the_correct_password(self):
        for _ in range(3):
            self.post('oscartest', 'Nope!2026')

        response = self.post('oscartest', 'Relay!2026')

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()['reason'], 'locked')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_a_success_clears_the_failure_count(self):
        self.post('oscartest', 'Nope!2026')
        self.post('oscartest', 'Relay!2026')
        self.client.post(reverse('accounts:logout'), content_type='application/json')

        response = self.post('oscartest', 'Nope!2026')

        self.assertEqual(response.json()['attempts_remaining'], 2)



    def test_inactive_account_cannot_log_in(self):
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])

        response = self.post('oscartest', 'Relay!2026')

        self.assertEqual(response.status_code, 400)
        self.assertNotIn('_auth_user_id', self.client.session)


class SessionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='oscartest', email='oscartest@sydney.edu.au', password='Relay!2026'
        )

    def login(self):
        return self.client.post(
            reverse('accounts:login'),
            {'identifier': 'oscartest', 'password': 'Relay!2026'},
            content_type='application/json',
        )

    def test_me_is_null_for_anonymous_visitors(self):
        response = self.client.get(reverse('accounts:me'))

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()['user'])

    def test_me_returns_the_signed_in_user(self):
        self.login()

        body = self.client.get(reverse('accounts:me')).json()

        self.assertEqual(body['user']['username'], 'oscartest')

    def test_logout_ends_the_session(self):
        self.login()

        self.client.post(reverse('accounts:logout'), content_type='application/json')

        self.assertIsNone(self.client.get(reverse('accounts:me')).json()['user'])

    def test_csrf_endpoint_sets_the_cookie(self):
        response = self.client.get(reverse('accounts:csrf'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('csrftoken', response.cookies)


@override_settings(PASSWORD_RESET_MAX_ATTEMPTS=3)
@patch('accounts.views.threading.Thread', new=SynchronousThread)
class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='oscartest', email='oscartest@sydney.edu.au', password='Relay!2026'
        )

    def request_code(self, email=None):
        return self.client.post(
            reverse('accounts:send-otp'),
            {'email': email or self.user.email, 'purpose': 'password_reset'},
            content_type='application/json',
        )

    def verify(self, code, email=None):
        return self.client.post(
            reverse('accounts:verify-otp'),
            {'email': email or self.user.email, 'purpose': 'password_reset', 'code': code},
            content_type='application/json',
        )

    def confirm(self, ticket, password='NewRelay!2026'):
        return self.client.post(
            reverse('accounts:reset-confirm'),
            {'ticket': ticket, 'password': password, 'confirm_password': password},
            content_type='application/json',
        )

    def issued_code(self):
        self.request_code()
        return mail.outbox[-1].body.split('reset code is ')[1].split()[0]

    def test_request_emails_a_six_digit_code(self):
        response = self.request_code()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        code = mail.outbox[0].body.split('reset code is ')[1].split()[0]
        self.assertRegex(code, r'^[0-9]{6}$')

    def test_unknown_address_gets_the_same_answer_and_no_email(self):
        known = self.request_code().json()['detail']
        cache.clear()
        mail.outbox.clear()

        response = self.request_code('nobody@sydney.edu.au')

        self.assertEqual(response.json()['detail'], known)
        self.assertEqual(len(mail.outbox), 0)

    def test_the_code_is_not_stored_in_the_clear(self):
        code = self.issued_code()
        record = cache.get(f'otp_password_reset_{self.user.email}')

        self.assertNotIn(code, record['code'])
        from django.contrib.auth.hashers import check_password
        self.assertTrue(check_password(code, record['code']))

    def test_correct_code_returns_a_ticket(self):
        code = self.issued_code()

        response = self.verify(code)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ticket'])

    def test_wrong_code_counts_down_then_stops_accepting(self):
        code = self.issued_code()

        first = self.verify('000000')
        self.assertIn('2 tries left', str(first.json()))
        self.verify('000000')
        third = self.verify('000000')
        self.assertIn('Too many', str(third.json()))

        self.assertEqual(self.verify(code).status_code, 400)

    def test_requesting_again_invalidates_the_previous_code(self):
        first = self.issued_code()
        second = self.issued_code()

        self.assertNotEqual(first, second)
        self.assertEqual(self.verify(first).status_code, 400)
        self.assertEqual(self.verify(second).status_code, 200)

    def test_expired_code_is_rejected(self):
        code = self.issued_code()
        cache.delete(f'otp_password_reset_{self.user.email}')

        self.assertEqual(self.verify(code).status_code, 400)

    def test_confirm_changes_the_password(self):
        ticket = self.verify(self.issued_code()).json()['ticket']

        response = self.confirm(ticket)

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewRelay!2026'))
        self.assertFalse(self.user.check_password('Relay!2026'))

    def test_ticket_is_single_use(self):
        ticket = self.verify(self.issued_code()).json()['ticket']
        self.confirm(ticket)

        response = self.confirm(ticket, password='Another!2026')

        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewRelay!2026'))

    def test_expired_ticket_is_rejected(self):
        ticket = self.verify(self.issued_code()).json()['ticket']
        cache.delete(f'ticket_password_reset_{ticket}')

        self.assertEqual(self.confirm(ticket).status_code, 400)

    def test_confirm_enforces_the_password_policy(self):
        ticket = self.verify(self.issued_code()).json()['ticket']

        response = self.confirm(ticket, password='abc')

        self.assertEqual(response.status_code, 400)
        self.assertIn('8 characters', ' '.join(response.json()['password']))

    def test_confirm_requires_a_matching_confirmation(self):
        ticket = self.verify(self.issued_code()).json()['ticket']

        response = self.client.post(
            reverse('accounts:reset-confirm'),
            {'ticket': ticket, 'password': 'NewRelay!2026',
             'confirm_password': 'NewRelay!2027'},
            content_type='application/json',
        )

        self.assertEqual(response.json()['confirm_password'], ['Passwords do not match.'])

    def test_a_reset_ends_existing_sessions(self):
        self.client.post(
            reverse('accounts:login'),
            {'identifier': 'oscartest', 'password': 'Relay!2026'},
            content_type='application/json',
        )
        self.assertIsNotNone(self.client.get(reverse('accounts:me')).json()['user'])

        ticket = self.verify(self.issued_code()).json()['ticket']
        self.confirm(ticket)

        self.assertIsNone(self.client.get(reverse('accounts:me')).json()['user'])


class RatingTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user(
            username='seller', email='seller@sydney.edu.au', password='Market!2026'
        )
        self.raters = [
            User.objects.create_user(
                username=f'rater{index}',
                email=f'rater{index}@sydney.edu.au',
                password='Market!2026',
            )
            for index in range(3)
        ]

    def test_summary_is_empty_without_ratings(self):
        self.assertEqual(
            Rating.summary_for(self.seller), {'average': None, 'count': 0}
        )

    def test_average_is_the_arithmetic_mean(self):
        for rater, score in zip(self.raters, [5, 4, 3]):
            Rating.objects.create(subject=self.seller, rater=rater, score=score)

        self.assertEqual(Rating.summary_for(self.seller), {'average': 4.0, 'count': 3})

    def test_average_is_rounded_to_one_decimal(self):
        for rater, score in zip(self.raters, [5, 5, 4]):
            Rating.objects.create(subject=self.seller, rater=rater, score=score)

        self.assertEqual(Rating.summary_for(self.seller)['average'], 4.7)

    def test_a_rater_cannot_rate_the_same_person_twice(self):
        Rating.objects.create(subject=self.seller, rater=self.raters[0], score=5)

        with self.assertRaises(IntegrityError):
            Rating.objects.create(subject=self.seller, rater=self.raters[0], score=1)

    def test_scores_outside_one_to_five_are_rejected(self):
        for bad in [0, 6]:
            with self.subTest(score=bad):
                with transaction.atomic():
                    with self.assertRaises(IntegrityError):
                        Rating.objects.create(
                            subject=self.seller, rater=self.raters[0], score=bad
                        )

    def test_nobody_can_rate_themselves(self):
        with self.assertRaises(IntegrityError):
            Rating.objects.create(subject=self.seller, rater=self.seller, score=5)


class NotificationReadTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='reader', email='reader@sydney.edu.au', password='Market!2026'
        )
        self.note = Notification.objects.create(
            user=self.user, kind=Notification.Kind.SAVED_SOLD, title='Desk was sold'
        )

    def url(self, pk):
        return reverse('accounts:notification-read', args=[pk])

    def test_reading_one_marks_only_that_row(self):
        other = Notification.objects.create(
            user=self.user, kind=Notification.Kind.SAVED_RESERVED, title='Lamp reserved'
        )
        self.client.force_login(self.user)

        response = self.client.post(self.url(self.note.pk))
        self.note.refresh_from_db()
        other.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['is_read'])
        self.assertTrue(self.note.is_read)
        self.assertFalse(other.is_read)

    def test_reading_twice_keeps_the_first_timestamp(self):
        self.client.force_login(self.user)
        self.client.post(self.url(self.note.pk))
        self.note.refresh_from_db()
        first = self.note.read_at

        self.client.post(self.url(self.note.pk))
        self.note.refresh_from_db()
        self.assertEqual(self.note.read_at, first)

    def test_unread_count_drops_by_one(self):
        Notification.objects.create(
            user=self.user, kind=Notification.Kind.SAVED_SOLD, title='Chair sold'
        )
        self.client.force_login(self.user)

        before = self.client.get(reverse('accounts:notifications-unread')).json()['count']
        self.client.post(self.url(self.note.pk))
        after = self.client.get(reverse('accounts:notifications-unread')).json()['count']
        self.assertEqual(after, before - 1)

    def test_strangers_cannot_read_someone_elses_notification(self):
        intruder = User.objects.create_user(
            username='intruder', email='intruder@sydney.edu.au', password='Market!2026'
        )
        self.client.force_login(intruder)

        self.assertEqual(self.client.post(self.url(self.note.pk)).status_code, 404)
        self.note.refresh_from_db()
        self.assertFalse(self.note.is_read)

    def test_anonymous_cannot_read(self):
        self.assertEqual(self.client.post(self.url(self.note.pk)).status_code, 403)


class ProfileViewTests(TestCase):
    def setUp(self):
        self.url = reverse('accounts:profile')
        self.user = User.objects.create_user(
            username='profiled', email='profiled@sydney.edu.au', password='Market!2026'
        )

    def listing(self, status='available'):
        from catalog.models import Category, Product

        category = Category.objects.get_or_create(name='Books')[0]
        return Product.objects.create(
            seller=self.user, category=category, title='Item',
            description='Something', price=10, condition='good', status=status,
        )

    def test_anonymous_is_refused(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_a_seller_without_ratings_reports_none(self):
        self.client.force_login(self.user)
        body = self.client.get(self.url).json()

        self.assertIsNone(body['rating_average'])
        self.assertEqual(body['rating_count'], 0)
        self.assertEqual(body['sold_count'], 0)
        self.assertEqual(body['listing_count'], 0)

    def test_counts_reflect_the_sellers_listings(self):
        self.listing()
        self.listing(status='sold')
        self.listing(status='sold')
        self.client.force_login(self.user)

        body = self.client.get(self.url).json()
        self.assertEqual(body['listing_count'], 3)
        self.assertEqual(body['sold_count'], 2)

    def test_ratings_are_averaged(self):
        for score in (5, 4):
            rater = User.objects.create_user(
                username=f'rater{score}', email=f'rater{score}@sydney.edu.au',
                password='Market!2026',
            )
            Rating.objects.create(rater=rater, subject=self.user, score=score)
        self.client.force_login(self.user)

        body = self.client.get(self.url).json()
        self.assertEqual(body['rating_average'], 4.5)
        self.assertEqual(body['rating_count'], 2)

    def test_date_joined_is_returned(self):
        self.client.force_login(self.user)
        self.assertIn('date_joined', self.client.get(self.url).json())

    def test_display_name_can_be_changed(self):
        self.client.force_login(self.user)
        response = self.client.patch(
            self.url, {'display_name': '  Oscar  '}, content_type='application/json'
        )
        self.user.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.user.display_name, 'Oscar')
        self.assertEqual(response.json()['user']['display_name'], 'Oscar')

    def test_display_name_can_be_cleared(self):
        self.user.display_name = 'Something'
        self.user.save(update_fields=['display_name'])
        self.client.force_login(self.user)

        self.client.patch(
            self.url, {'display_name': ''}, content_type='application/json'
        )
        self.user.refresh_from_db()
        self.assertEqual(self.user.display_name, '')

    def test_an_overlong_display_name_is_rejected(self):
        self.client.force_login(self.user)
        response = self.client.patch(
            self.url, {'display_name': 'x' * 61}, content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)

    def test_the_profile_only_ever_describes_the_caller(self):
        stranger = User.objects.create_user(
            username='stranger', email='stranger@sydney.edu.au', password='Market!2026'
        )
        self.client.force_login(stranger)

        body = self.client.get(self.url).json()
        self.assertEqual(body['user']['username'], 'stranger')


class PublicProfileTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user(
            username='publicseller', email='publicseller@sydney.edu.au',
            password='Market!2026', display_name='Public Seller',
        )
        self.rater = User.objects.create_user(
            username='thereviewer', email='thereviewer@sydney.edu.au',
            password='Market!2026',
        )

    def url(self, username):
        return reverse('members:detail', args=[username])

    def test_a_visitor_can_read_a_members_profile(self):
        body = self.client.get(self.url('publicseller')).json()

        self.assertEqual(body['username'], 'publicseller')
        self.assertEqual(body['display_name'], 'Public Seller')
        self.assertIn('date_joined', body)
        self.assertEqual(body['reviews'], [])

    def test_reviews_carry_the_comment_and_the_rater(self):
        Rating.objects.create(
            rater=self.rater, subject=self.seller, score=5,
            comment='Fast and friendly.',
        )
        body = self.client.get(self.url('publicseller')).json()

        self.assertEqual(body['rating_average'], 5.0)
        self.assertEqual(body['rating_count'], 1)
        review = body['reviews'][0]
        self.assertEqual(review['score'], 5)
        self.assertEqual(review['comment'], 'Fast and friendly.')
        self.assertEqual(review['rater']['username'], 'thereviewer')

    def test_reviews_are_newest_first(self):
        for score in (3, 4, 5):
            rater = User.objects.create_user(
                username=f'r{score}', email=f'r{score}@sydney.edu.au',
                password='Market!2026',
            )
            Rating.objects.create(
                rater=rater, subject=self.seller, score=score, comment=f'n{score}'
            )
        body = self.client.get(self.url('publicseller')).json()
        self.assertEqual([r['comment'] for r in body['reviews']], ['n5', 'n4', 'n3'])

    def test_the_username_lookup_is_case_insensitive(self):
        self.assertEqual(self.client.get(self.url('PublicSeller')).status_code, 200)

    def test_a_username_with_a_null_byte_is_a_404_not_a_crash(self):
        response = self.client.get(self.url('\x00'))
        self.assertEqual(response.status_code, 404)

    def test_hostile_usernames_do_not_match_anything(self):
        for hostile in ("' OR 1=1", "x" * 300, "%2e%2e"):
            response = self.client.get(f'/api/users/{hostile}/')
            self.assertEqual(response.status_code, 404)

    def test_a_slash_cannot_be_smuggled_into_the_username(self):
        from django.urls import NoReverseMatch

        with self.assertRaises(NoReverseMatch):
            self.url('../../etc/passwd')

    def test_an_unknown_member_is_a_404(self):
        self.assertEqual(self.client.get(self.url('ghost')).status_code, 404)

    def test_a_suspended_member_is_hidden(self):
        self.seller.is_active = False
        self.seller.save(update_fields=['is_active'])
        self.assertEqual(self.client.get(self.url('publicseller')).status_code, 404)

    def test_the_payload_leaks_no_private_fields(self):
        body = self.client.get(self.url('publicseller')).json()
        for private in ('email', 'password', 'id', 'is_active', 'last_login'):
            self.assertNotIn(private, body)


class AvailabilityLeakTests(TestCase):
    def setUp(self):
        self.url = reverse('accounts:availability')
        self.member = User.objects.create_user(
            username='takenname', email='taken@sydney.edu.au', password='Market!2026'
        )

    def test_the_email_answer_never_reveals_registration(self):
        for address in ('taken@sydney.edu.au', 'free@sydney.edu.au'):
            body = self.client.get(f'{self.url}?email={address}').json()
            self.assertNotIn('available', body['email'])

    def test_a_registered_and_an_unused_address_look_identical(self):
        taken = self.client.get(f'{self.url}?email=taken@sydney.edu.au').json()
        free = self.client.get(f'{self.url}?email=free@sydney.edu.au').json()
        self.assertEqual(
            {k: v for k, v in taken['email'].items() if k != 'value'},
            {k: v for k, v in free['email'].items() if k != 'value'},
        )

    def test_the_domain_check_still_works(self):
        good = self.client.get(f'{self.url}?email=someone@sydney.edu.au').json()
        bad = self.client.get(f'{self.url}?email=someone@gmail.com').json()
        self.assertTrue(good['email']['educational'])
        self.assertFalse(bad['email']['educational'])

    def test_usernames_are_still_reported_because_they_are_public(self):
        body = self.client.get(f'{self.url}?username=takenname').json()
        self.assertFalse(body['username']['available'])
        self.assertIn('suggestion', body['username'])


class NotificationSurvivalTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='keeper', email='keeper@sydney.edu.au', password='Market!2026'
        )

    def make_product(self):
        from catalog.models import Category, Product

        tag = f'vanishing{User.objects.count()}'
        seller = User.objects.create_user(
            username=tag, email=f'{tag}@sydney.edu.au', password='Market!2026'
        )
        return Product.objects.create(
            seller=seller, category=Category.objects.get_or_create(name='Books')[0],
            title='Doomed', description='x', price=5, condition='good',
        )

    def test_a_notification_outlives_the_listing_it_mentions(self):
        product = self.make_product()
        note = Notification.objects.create(
            user=self.user, kind=Notification.Kind.SAVED_SOLD,
            title='Doomed was sold', product=product,
        )
        product.soft_delete()
        note.refresh_from_db()

        self.assertEqual(note.product.title, 'Doomed')
        self.assertEqual(note.title, 'Doomed was sold')

    def test_the_list_endpoint_drops_the_link_to_a_deleted_listing(self):
        product = self.make_product()
        Notification.objects.create(
            user=self.user, kind=Notification.Kind.SAVED_SOLD,
            title='Doomed was sold', product=product,
        )
        product.soft_delete()
        self.client.force_login(self.user)

        response = self.client.get(reverse('accounts:notifications'))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()[0]['product_id'])
        self.assertEqual(response.json()[0]['title'], 'Doomed was sold')

    def test_a_live_listing_keeps_its_link(self):
        product = self.make_product()
        Notification.objects.create(
            user=self.user, kind=Notification.Kind.SAVED_SOLD,
            title='Doomed was sold', product=product,
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse('accounts:notifications'))
        self.assertEqual(response.json()[0]['product_id'], product.id)

    def test_the_list_stays_flat_however_many_listings_it_mentions(self):
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        for _ in range(6):
            Notification.objects.create(
                user=self.user, kind=Notification.Kind.SAVED_SOLD,
                title='Doomed was sold', product=self.make_product(),
            )
        self.client.force_login(self.user)

        with CaptureQueriesContext(connection) as captured:
            self.client.get(reverse('accounts:notifications'))

        self.assertLess(len(captured), 6)


class EmailProviderTests(SimpleTestCase):
    def test_default_provider_is_resend(self):
        from . import emails
        self.assertIsInstance(emails.EMAIL_PROVIDER, emails.ResendEmailProvider)

    def test_resend_provider_posts_to_resend_api(self):
        import json
        from unittest.mock import MagicMock, patch
        from django.test import override_settings
        from .emails import ResendEmailProvider

        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.__enter__.return_value = mock_resp

        provider = ResendEmailProvider(api_key='re_test_key', from_email='UniMarket <noreply@example.com>')
        with (
            override_settings(EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend'),
            patch('urllib.request.urlopen', return_value=mock_resp) as mock_urlopen,
        ):
            provider.send('student@sydney.edu.au', 'Verify', 'Code 123456')

        req = mock_urlopen.call_args.args[0]
        self.assertEqual(req.full_url, 'https://api.resend.com/emails')
        self.assertEqual(req.get_header('Authorization'), 'Bearer re_test_key')
        body = json.loads(req.data.decode('utf-8'))
        self.assertEqual(body['to'], ['student@sydney.edu.au'])
        self.assertEqual(body['subject'], 'Verify')
        self.assertEqual(body['text'], 'Code 123456')

    def test_gmail_provider_uses_django_send_mail(self):
        from unittest.mock import patch
        from . import emails

        with patch.object(emails, 'EMAIL_PROVIDER', emails.GmailEmailProvider()):
            emails.send_verification_code('student@sydney.edu.au', '654321')

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['student@sydney.edu.au'])
        self.assertIn('654321', mail.outbox[0].body)
