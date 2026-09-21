from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import PasswordResetCode, User

VALID = {
    'username': 'oscartest',
    'email': 'oscartest@sydney.edu.au',
    'code': '123456',
    'password': 'Relay!2026',
    'confirm_password': 'Relay!2026',
}


class RegistrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('accounts:register')

    def post(self, cache_code=None, **overrides):
        data = {**VALID, **overrides}
        if 'code' in data:
            cache_code = cache_code if cache_code is not None else data['code']
            cache.set(f"email_verification_{data['email'].lower()}", cache_code)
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

    def test_rejects_invalid_code(self):
        response = self.post(code='654321', cache_code='123456')
        self.assertEqual(response.status_code, 400)
        self.assertIn('code', response.json())

    def test_rejects_non_educational_domain(self):
        # We don't need to test code since email validation fails first, but we supply it.
        response = self.post(email='oscar.test@gmail.com')

        self.assertEqual(response.status_code, 400)
        self.assertIn('educational', response.json()['email'][0])
        self.assertFalse(User.objects.exists())

    def test_rejects_duplicate_username_case_insensitively_with_suggestion(self):
        self.post()
        cache.clear()

        response = self.post(username='OscarTest', email='other@sydney.edu.au')

        self.assertEqual(response.status_code, 400)
        self.assertIn('OscarTest01', response.json()['username'][0])

    def test_rejects_duplicate_email_case_insensitively(self):
        self.post()
        cache.clear()

        response = self.post(username='someoneelse', email='OscarTest@Sydney.Edu.Au')

        self.assertEqual(response.status_code, 400)
        self.assertIn('already exists', response.json()['email'][0])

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
        response = self.post(email='oscar.test@gmail.com', password='abc123',
                             confirm_password='abc123')

        body = response.json()
        self.assertIn('email', body)
        self.assertIn('password', body)

    def test_email_is_stored_lowercased(self):
        self.post(email='OscarTest@Sydney.Edu.Au')
        self.assertEqual(User.objects.get().email, 'oscartest@sydney.edu.au')

    def test_accepts_valid_edu_domains(self):
        for address in ['a@uni.sydney.edu.au', 'b@mit.edu', 'c@oxford.edu.uk']:
            with self.subTest(address=address):
                cache.clear()
                User.objects.all().delete()
                response = self.post(username='someone', email=address)
                self.assertEqual(response.status_code, 201, response.json())

    def test_rejects_a_domain_that_merely_ends_in_the_same_letters(self):
        for address in ['a@notedu.au', 'b@fakeedu.au', 'c@edu.au.evil.com', 'd@edu.com']:
            with self.subTest(address=address):
                cache.clear()
                response = self.post(email=address)
                self.assertEqual(response.status_code, 400)
                self.assertIn('educational', response.json()['email'][0])


class SendVerificationCodeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('accounts:send_verification_code')

    def post(self, email):
        return self.client.post(self.url, {'email': email}, content_type='application/json')

    def test_sends_a_six_digit_code_to_an_educational_email(self):
        response = self.post('oscartest@sydney.edu.au')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        code = cache.get('email_verification_oscartest@sydney.edu.au')
        self.assertRegex(code, r'^[0-9]{6}$')
        self.assertIn(code, mail.outbox[0].body)

    def test_rejects_existing_user(self):
        User.objects.create_user(
            username='oscartest', email='oscartest@sydney.edu.au', password='Relay!2026'
        )
        response = self.post('oscartest@sydney.edu.au')
        self.assertEqual(response.status_code, 400)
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
        self.assertFalse(body['email']['available'])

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
class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='oscartest', email='oscartest@sydney.edu.au', password='Relay!2026'
        )

    def request_code(self, email=None):
        return self.client.post(
            reverse('accounts:reset-request'),
            {'email': email or self.user.email},
            content_type='application/json',
        )

    def verify(self, code, email=None):
        return self.client.post(
            reverse('accounts:reset-verify'),
            {'email': email or self.user.email, 'code': code},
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
        record = PasswordResetCode.objects.get()

        self.assertNotIn(code, record.code_hash)
        self.assertTrue(record.matches(code))

    def test_correct_code_returns_a_ticket(self):
        code = self.issued_code()

        response = self.verify(code)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ticket'])

    def test_wrong_code_counts_down_then_stops_accepting(self):
        code = self.issued_code()

        first = self.verify('000000')
        self.assertEqual(first.json()['attempts_remaining'], 2)
        self.verify('000000')
        third = self.verify('000000')
        self.assertEqual(third.json()['reason'], 'exhausted')

        self.assertEqual(self.verify(code).status_code, 400)

    def test_requesting_again_invalidates_the_previous_code(self):
        first = self.issued_code()
        second = self.issued_code()

        self.assertNotEqual(first, second)
        self.assertEqual(self.verify(first).status_code, 400)
        self.assertEqual(self.verify(second).status_code, 200)

    def test_expired_code_is_rejected(self):
        code = self.issued_code()
        record = PasswordResetCode.objects.first()
        record.expires_at = timezone.now() - timezone.timedelta(minutes=1)
        record.save(update_fields=['expires_at'])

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
        record = PasswordResetCode.objects.get(ticket=ticket)
        record.ticket_expires_at = timezone.now() - timezone.timedelta(minutes=1)
        record.save(update_fields=['ticket_expires_at'])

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
