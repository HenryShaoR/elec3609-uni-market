from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import EmailVerificationToken, User

VALID = {
    'username': 'oscartest',
    'email': 'oscartest@sydney.edu.au',
    'password': 'Relay!2026',
    'confirm_password': 'Relay!2026',
}


@override_settings(ALLOWED_EMAIL_SUFFIXES=['edu.au'])
class RegistrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('accounts:register')

    def post(self, **overrides):
        return self.client.post(self.url, {**VALID, **overrides}, content_type='application/json')

    def test_creates_unverified_account_and_sends_one_email(self):
        response = self.post()

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username='oscartest')
        self.assertFalse(user.is_email_verified)
        self.assertFalse(user.can_trade)
        self.assertTrue(user.check_password(VALID['password']))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(user.email, mail.outbox[0].to)

    def test_password_is_never_echoed_back(self):
        body = self.post().json()
        self.assertNotIn('password', body['user'])
        self.assertNotIn(VALID['password'], str(body))

    def test_rejects_non_educational_domain(self):
        response = self.post(email='oscar.test@gmail.com')

        self.assertEqual(response.status_code, 400)
        self.assertIn('educational', response.json()['email'][0])
        self.assertFalse(User.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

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

    def test_accepts_any_subdomain_of_the_allowed_suffix(self):
        for address in ['a@uni.sydney.edu.au', 'b@student.uts.edu.au', 'c@edu.au']:
            with self.subTest(address=address):
                cache.clear()
                User.objects.all().delete()
                response = self.post(username='someone', email=address)
                self.assertEqual(response.status_code, 201, response.json())

    def test_rejects_a_domain_that_merely_ends_in_the_same_letters(self):
        for address in ['a@notedu.au', 'b@fakeedu.au', 'c@edu.au.evil.com']:
            with self.subTest(address=address):
                cache.clear()
                response = self.post(email=address)
                self.assertEqual(response.status_code, 400)
                self.assertIn('educational', response.json()['email'][0])


@override_settings(ALLOWED_EMAIL_SUFFIXES=['edu.au'])
class VerificationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='oscartest', email='oscartest@sydney.edu.au', password='Relay!2026'
        )
        self.token = EmailVerificationToken.issue_for(self.user)
        self.url = reverse('accounts:verify-email')

    def post(self, token):
        return self.client.post(self.url, {'token': token}, content_type='application/json')

    def test_valid_token_verifies_and_enables_trading(self):
        response = self.post(self.token.token)

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_email_verified)
        self.assertTrue(self.user.can_trade)
        self.assertIsNotNone(self.user.email_verified_at)

    def test_unknown_token_is_rejected(self):
        response = self.post('garbage')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['reason'], 'invalid')
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_email_verified)

    def test_expired_token_is_rejected(self):
        self.token.expires_at = timezone.now() - timezone.timedelta(minutes=1)
        self.token.save(update_fields=['expires_at'])

        response = self.post(self.token.token)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['reason'], 'expired')
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_email_verified)

    def test_token_is_single_use(self):
        self.post(self.token.token)
        second = self.post(self.token.token)

        self.assertEqual(second.json()['reason'], 'already_verified')

    def test_issuing_a_new_token_invalidates_the_previous_one(self):
        replacement = EmailVerificationToken.issue_for(self.user)

        self.assertNotEqual(replacement.token, self.token.token)
        self.token.refresh_from_db()
        self.assertFalse(self.token.is_usable)
        self.assertEqual(self.post(self.token.token).status_code, 400)
        self.assertEqual(self.post(replacement.token).status_code, 200)


@override_settings(ALLOWED_EMAIL_SUFFIXES=['edu.au'])
class ResendVerificationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='oscartest', email='oscartest@sydney.edu.au', password='Relay!2026'
        )
        self.url = reverse('accounts:resend')

    def post(self, email):
        return self.client.post(self.url, {'email': email}, content_type='application/json')

    def test_sends_a_fresh_link_to_an_unverified_account(self):
        response = self.post(self.user.email)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(EmailVerificationToken.objects.filter(user=self.user).exists())

    def test_unknown_address_gets_the_same_answer_and_no_email(self):
        known = self.post(self.user.email).json()['detail']
        cache.clear()
        mail.outbox.clear()

        response = self.post('nobody@sydney.edu.au')

        self.assertEqual(response.json()['detail'], known)
        self.assertEqual(len(mail.outbox), 0)

    def test_verified_account_gets_no_new_link(self):
        self.user.mark_email_verified()

        self.post(self.user.email)

        self.assertEqual(len(mail.outbox), 0)


@override_settings(ALLOWED_EMAIL_SUFFIXES=['edu.au'])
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
