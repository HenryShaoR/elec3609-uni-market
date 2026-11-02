from django.contrib.auth.password_validation import (
    CommonPasswordValidator,
    MinimumLengthValidator,
    UserAttributeSimilarityValidator,
    get_default_password_validators,
)
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .models import User


class PasswordPolicyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.email = 'campusidentity@sydney.edu.au'
        self.ticket = 'password-policy-test'

    def register(self, password):
        cache.set(f'ticket_registration_{self.ticket}', self.email)
        return self.client.post(
            reverse('accounts:register'),
            {
                'ticket': self.ticket,
                'username': 'oscartest',
                'display_name': 'River Willow',
                'password': password,
                'confirm_password': password,
            },
            content_type='application/json',
        )

    def reset(self, password):
        cache.set(f'ticket_password_reset_{self.ticket}', self.email)
        return self.client.post(
            reverse('accounts:reset-confirm'),
            {
                'ticket': self.ticket,
                'password': password,
                'confirm_password': password,
            },
            content_type='application/json',
        )

    def assert_password_rejected(self, response, message):
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn(message, ' '.join(response.json()['password']))

    def test_requested_validators_are_enabled(self):
        validators = get_default_password_validators()
        for validator_type in (
            CommonPasswordValidator,
            MinimumLengthValidator,
            UserAttributeSimilarityValidator,
        ):
            with self.subTest(validator=validator_type.__name__):
                self.assertTrue(any(isinstance(v, validator_type) for v in validators))

    def test_registration_rejects_common_passwords(self):
        for password in ('password1', 'test', 'admin', 'letmein123'):
            with self.subTest(password=password):
                self.assert_password_rejected(self.register(password), 'too common')
                self.assertFalse(User.objects.exists())
                self.assertIsNotNone(cache.get(f'ticket_registration_{self.ticket}'))

    def test_registration_rejects_short_passwords(self):
        self.assert_password_rejected(self.register('Qz!7'), 'too short')
        self.assertFalse(User.objects.exists())

    def test_registration_rejects_passwords_similar_to_account_details(self):
        for password, attribute in (
            ('OscarTest!2026', 'username'),
            ('CampusIdentity!2026', 'email'),
            ('River Willow!2026', 'display name'),
        ):
            with self.subTest(attribute=attribute):
                self.assert_password_rejected(self.register(password), 'too similar')
                self.assertFalse(User.objects.exists())

    def test_registration_accepts_an_unrelated_password(self):
        response = self.register('Cobalt!Lantern84')

        self.assertEqual(response.status_code, 201, response.content)
        user = User.objects.get(username='oscartest')
        self.assertTrue(user.check_password('Cobalt!Lantern84'))
        self.assertIsNone(cache.get(f'ticket_registration_{self.ticket}'))

    def test_reset_enforces_all_three_validators_for_users_and_admins(self):
        user = User.objects.create_user(
            username='oscartest',
            email=self.email,
            display_name='River Willow',
            password='Cobalt!Lantern84',
        )
        for is_staff in (False, True):
            user.is_staff = is_staff
            user.save(update_fields=['is_staff'])
            for password, message in (
                ('password1', 'too common'),
                ('test', 'too common'),
                ('admin', 'too common'),
                ('Qz!7', 'too short'),
                ('OscarTest!2026', 'too similar'),
                ('CampusIdentity!2026', 'too similar'),
                ('River Willow!2026', 'too similar'),
            ):
                with self.subTest(is_staff=is_staff, password=password):
                    cache.clear()
                    self.assert_password_rejected(self.reset(password), message)
                    user.refresh_from_db()
                    self.assertTrue(user.check_password('Cobalt!Lantern84'))
                    self.assertIsNotNone(cache.get(f'ticket_password_reset_{self.ticket}'))

    def test_admin_can_reset_to_an_unrelated_password(self):
        user = User.objects.create_user(
            username='oscartest', email=self.email,
            password='Cobalt!Lantern84', is_staff=True,
        )

        response = self.reset('Lantern!Cobalt97')

        self.assertEqual(response.status_code, 200, response.content)
        user.refresh_from_db()
        self.assertTrue(user.check_password('Lantern!Cobalt97'))
        self.assertIsNone(cache.get(f'ticket_password_reset_{self.ticket}'))

    def test_policy_explains_common_password_and_similarity_checks(self):
        response = self.client.get(reverse('accounts:password-policy'))

        self.assertEqual(response.status_code, 200)
        guidance = ' '.join(response.json()['guidance'])
        self.assertIn('commonly used', guidance)
        self.assertIn('too similar', guidance)
