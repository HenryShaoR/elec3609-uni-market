import time
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import TOTPDevice
from .services import (
    build_otpauth_uri,
    generate_totp_secret,
    get_totp_token,
    verify_totp_token,
)

User = get_user_model()


class TOTPRFC6238VectorsTest(TestCase):
    """
    Test against official RFC 6238 Appendix B test vectors for HMAC-SHA1.
    Seed string in RFC: "12345678901234567890" (20 bytes).
    Base32 encoded: "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    """
    RFC_SECRET = 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ'

    def test_rfc_vectors(self):
        vectors = [
            (59, '287082'),
            (1111111109, '081804'),
            (1111111111, '050471'),
            (1234567890, '005924'),
            (2000000000, '279037'),
        ]
        for timestamp, expected_code in vectors:
            token = get_totp_token(self.RFC_SECRET, timestamp=timestamp, interval=30, digits=6)
            self.assertEqual(
                token,
                expected_code,
                f'Failed for timestamp {timestamp}: expected {expected_code}, got {token}',
            )


class TOTPServicesTest(TestCase):
    def test_generate_totp_secret_format(self):
        secret = generate_totp_secret()
        self.assertEqual(len(secret), 32)
        # Check valid base32 characters
        valid_chars = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ234567')
        self.assertTrue(set(secret).issubset(valid_chars))

    def test_verify_totp_token_valid_and_drift(self):
        secret = generate_totp_secret()
        now = 1700000000.0

        current_token = get_totp_token(secret, timestamp=now)
        prev_token = get_totp_token(secret, timestamp=now - 30)
        next_token = get_totp_token(secret, timestamp=now + 30)
        old_token = get_totp_token(secret, timestamp=now - 65)

        # Within default window (+/- 1)
        valid, step = verify_totp_token(secret, current_token, timestamp=now, window=1)
        self.assertTrue(valid)
        self.assertEqual(step, int(now // 30))

        valid, step = verify_totp_token(secret, prev_token, timestamp=now, window=1)
        self.assertTrue(valid)
        self.assertEqual(step, int((now - 30) // 30))

        valid, step = verify_totp_token(secret, next_token, timestamp=now, window=1)
        self.assertTrue(valid)
        self.assertEqual(step, int((now + 30) // 30))

        # Outside window
        valid, _ = verify_totp_token(secret, old_token, timestamp=now, window=1)
        self.assertFalse(valid)

    def test_verify_totp_token_invalid_formats(self):
        secret = generate_totp_secret()
        now = 1700000000.0

        # Wrong length
        valid, _ = verify_totp_token(secret, '123', timestamp=now)
        self.assertFalse(valid)

        # Non-digits
        valid, _ = verify_totp_token(secret, 'abcdef', timestamp=now)
        self.assertFalse(valid)

        # None
        valid, _ = verify_totp_token(secret, None, timestamp=now)
        self.assertFalse(valid)

    def test_build_otpauth_uri(self):
        secret = 'JBSWY3DPEHPK3PXP'
        uri = build_otpauth_uri(secret, account_name='testuser', issuer='UniMarket')
        self.assertTrue(uri.startswith('otpauth://totp/'))
        self.assertIn('testuser', uri)
        self.assertIn('secret=JBSWY3DPEHPK3PXP', uri)
        self.assertIn('issuer=UniMarket', uri)


class TOTPDeviceModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='totpuser', email='totpuser@sydney.edu.au', password='Password123!'
        )

    def test_create_or_regenerate_device(self):
        device1 = TOTPDevice.create_or_regenerate(self.user)
        self.assertFalse(device1.is_confirmed)
        self.assertIsNotNone(device1.secret)

        old_secret = device1.secret

        # Regenerating should create a fresh secret and reset confirmation
        device2 = TOTPDevice.create_or_regenerate(self.user)
        self.assertEqual(device1.pk, device2.pk)
        self.assertNotEqual(device2.secret, old_secret)
        self.assertFalse(device2.is_confirmed)

    def test_replay_attack_prevention(self):
        device = TOTPDevice.create_or_regenerate(self.user)
        now = 1700000000.0
        token = get_totp_token(device.secret, timestamp=now)

        # First verification succeeds
        success, _ = device.verify_token(token, window=1, timestamp=now)
        self.assertTrue(success)
        self.assertTrue(device.is_confirmed)
        self.assertIsNotNone(device.last_verified_step)

        # Immediate replay with same token fails
        replay_success, msg = device.verify_token(token, window=1, timestamp=now)
        self.assertFalse(replay_success)
        self.assertIn('already been used', msg)

    def test_expired_token_does_not_confirm_device_or_record_usage(self):
        device = TOTPDevice.objects.create(
            user=self.user, secret='GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ',
        )
        now = 1700000000.0
        token = get_totp_token(device.secret, timestamp=now - 90)
        success, message = device.verify_token(token, timestamp=now)
        self.assertFalse(success)
        self.assertEqual(message, 'Invalid or expired TOTP token.')
        device.refresh_from_db()
        self.assertFalse(device.is_confirmed)
        self.assertIsNone(device.last_verified_step)
        self.assertIsNone(device.last_used_at)

    def test_newer_token_is_accepted_after_replay_is_rejected(self):
        device = TOTPDevice.objects.create(
            user=self.user, secret='GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ',
        )
        now = 1700000000.0
        first = get_totp_token(device.secret, timestamp=now)
        self.assertTrue(device.verify_token(first, timestamp=now)[0])
        self.assertFalse(device.verify_token(first, timestamp=now)[0])
        newer = get_totp_token(device.secret, timestamp=now + 30)
        self.assertTrue(device.verify_token(newer, timestamp=now + 30)[0])
        device.refresh_from_db()
        self.assertEqual(device.last_verified_step, int((now + 30) // 30))
        self.assertTrue(device.is_confirmed)

    def test_regenerating_confirmed_device_resets_replay_state_and_invalidates_old_secret(self):
        old_secret = 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ'
        new_secret = 'JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP'
        now = 1700000000.0
        device = TOTPDevice.objects.create(user=self.user, secret=old_secret)
        old_token = get_totp_token(old_secret, timestamp=now)
        self.assertTrue(device.verify_token(old_token, timestamp=now)[0])

        with patch('totp.models.generate_totp_secret', return_value=new_secret):
            regenerated = TOTPDevice.create_or_regenerate(self.user)

        self.assertEqual(regenerated.pk, device.pk)
        self.assertEqual(TOTPDevice.objects.filter(user=self.user).count(), 1)
        self.assertEqual(regenerated.secret, new_secret)
        self.assertFalse(regenerated.is_confirmed)
        self.assertIsNone(regenerated.last_verified_step)
        self.assertFalse(regenerated.verify_token(old_token, timestamp=now)[0])
        new_token = get_totp_token(new_secret, timestamp=now)
        self.assertTrue(regenerated.verify_token(new_token, timestamp=now)[0])
        regenerated.refresh_from_db()
        self.assertTrue(regenerated.is_confirmed)
        self.assertEqual(regenerated.last_verified_step, int(now // 30))


class TOTPAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='alice', email='alice@sydney.edu.au', password='AlicePassword123!'
        )
        self.generate_url = reverse('totp:generate')
        self.verify_url = reverse('totp:verify')

    def test_generate_totp_unauthenticated_with_user_id(self):
        response = self.client.post(
            self.generate_url,
            {'user_id': self.user.id},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['user_id'], self.user.id)
        self.assertIn('secret', data)
        self.assertIn('token', data)
        self.assertIn('otpauth_url', data)
        self.assertEqual(len(data['token']), 6)
        self.assertFalse(data['is_confirmed'])

        # Device should now exist in DB
        device = TOTPDevice.objects.get(user=self.user)
        self.assertEqual(device.secret, data['secret'])

    def test_generate_totp_unauthenticated_with_identifier(self):
        response = self.client.post(
            self.generate_url,
            {'identifier': 'alice@sydney.edu.au'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['user_id'], self.user.id)

    def test_generate_totp_authenticated_without_user_id(self):
        self.client.force_login(self.user)
        response = self.client.post(self.generate_url, {}, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['user_id'], self.user.id)

    def test_regenerate_totp_endpoint(self):
        # Initial generation
        res1 = self.client.post(self.generate_url, {'user_id': self.user.id}, content_type='application/json')
        secret1 = res1.json()['secret']

        # Regenerate
        res2 = self.client.post(self.generate_url, {'user_id': self.user.id}, content_type='application/json')
        self.assertEqual(res2.status_code, 200)
        secret2 = res2.json()['secret']
        self.assertNotEqual(secret1, secret2)

    def test_generate_totp_nonexistent_user(self):
        response = self.client.post(
            self.generate_url,
            {'user_id': 999999},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('user_id', response.json())

    def test_generate_totp_unauthenticated_without_user_id_fails(self):
        response = self.client.post(
            self.generate_url,
            {},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('user_id', response.json())

    def test_verify_totp_as_mfa_creates_session(self):
        # 1. Generate TOTP secret
        gen_res = self.client.post(
            self.generate_url,
            {'user_id': self.user.id},
            content_type='application/json',
        )
        token = gen_res.json()['token']

        # Ensure no session exists before mfa verify
        self.assertNotIn('_auth_user_id', self.client.session)

        # 2. Verify TOTP with user_id in request body
        response = self.client.post(
            self.verify_url,
            {'user_id': self.user.id, 'token': token},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['verified'])
        self.assertEqual(data['user']['id'], self.user.id)
        self.assertEqual(data['user']['username'], 'alice')

        # 3. Authenticated session MUST now exist!
        self.assertEqual(self.client.session['_auth_user_id'], str(self.user.id))

    def test_verify_mfa_alias_endpoint(self):
        gen_res = self.client.post(
            self.generate_url,
            {'user_id': self.user.id},
            content_type='application/json',
        )
        token = gen_res.json()['token']

        response = self.client.post(
            self.verify_url,
            {'user_id': self.user.id, 'token': token},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['verified'])
        self.assertEqual(self.client.session['_auth_user_id'], str(self.user.id))

    def test_verify_totp_invalid_token(self):
        self.client.post(
            self.generate_url,
            {'user_id': self.user.id},
            content_type='application/json',
        )
        response = self.client.post(
            self.verify_url,
            {'user_id': self.user.id, 'token': '000000'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()['verified'])
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_verify_totp_device_not_setup(self):
        # User has no device created yet
        response = self.client.post(
            self.verify_url,
            {'user_id': self.user.id, 'token': '123456'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()['verified'])
        self.assertIn('not set up', response.json()['detail'])

    def test_verify_totp_replay_rejected(self):
        gen_res = self.client.post(
            self.generate_url,
            {'user_id': self.user.id},
            content_type='application/json',
        )
        token = gen_res.json()['token']

        # First verification succeeds
        r1 = self.client.post(
            self.verify_url,
            {'user_id': self.user.id, 'token': token},
            content_type='application/json',
        )
        self.assertEqual(r1.status_code, 200)

        # Clear session to simulate unauthenticated retry of same token
        self.client.logout()

        # Immediate second verification fails due to replay
        r2 = self.client.post(
            self.verify_url,
            {'user_id': self.user.id, 'token': token},
            content_type='application/json',
        )
        self.assertEqual(r2.status_code, 400)
        self.assertFalse(r2.json()['verified'])
        self.assertIn('already been used', r2.json()['detail'])

    def test_disable_totp_endpoint(self):
        self.client.post(self.generate_url, {'user_id': self.user.id}, content_type='application/json')
        self.assertTrue(TOTPDevice.objects.filter(user=self.user).exists())

        self.client.force_login(self.user)
        disable_url = reverse('totp:disable')
        res = self.client.post(disable_url, {}, content_type='application/json')
        self.assertEqual(res.status_code, 200)
        self.assertFalse(TOTPDevice.objects.filter(user=self.user).exists())

    def test_profile_mfa_status(self):
        profile_url = reverse('accounts:profile')
        self.client.force_login(self.user)

        # Before setup -> mfa_enabled is False
        res = self.client.get(profile_url)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()['mfa_enabled'])
        self.assertFalse(res.json()['user']['mfa_enabled'])

        # Setup and confirm device
        device = TOTPDevice.create_or_regenerate(self.user)
        device.is_confirmed = True
        device.save()

        # After setup -> mfa_enabled is True
        res = self.client.get(profile_url)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['mfa_enabled'])
        self.assertTrue(res.json()['user']['mfa_enabled'])

    def test_login_flow_with_mfa(self):
        login_url = reverse('accounts:login')

        # User without MFA -> login returns mfa_enabled False
        res = self.client.post(
            login_url,
            {'identifier': 'alice', 'password': 'AlicePassword123!'},
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json().get('mfa_enabled'))
        self.assertIn('user', res.json())
        self.client.logout()

        # Set up confirmed TOTP device for self.user
        device = TOTPDevice.create_or_regenerate(self.user)
        device.is_confirmed = True
        device.save()

        # Step 1: Login with correct credentials but no totp -> returns mfa_enabled: True
        res = self.client.post(
            login_url,
            {'identifier': 'alice', 'password': 'AlicePassword123!'},
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json().get('mfa_enabled'))
        self.assertNotIn('user', res.json())

        # Step 2: Login with wrong totp -> 400
        res = self.client.post(
            login_url,
            {'identifier': 'alice', 'password': 'AlicePassword123!', 'totp': '000000'},
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn('totp', res.json().get('fields', {}))

        # Step 3: Login with valid totp (second request with all three fields) -> 200 and session created
        token = device.generate_token()
        res = self.client.post(
            login_url,
            {'identifier': 'alice', 'password': 'AlicePassword123!', 'totp': token},
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn('user', res.json())
        self.assertTrue(res.json().get('mfa_enabled'))
        self.assertTrue(res.json()['user']['mfa_enabled'])
        self.assertEqual(res.json()['user']['id'], self.user.id)

        # Verify session is authenticated
        me_url = reverse('accounts:me')
        me_res = self.client.get(me_url)
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()['user']['id'], self.user.id)


class TOTPValidationTests(TestCase):
    """Validate account lookup, token input, and authentication side effects."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username='mfa_reader', email='mfa_reader@sydney.edu.au',
        )
        cls.inactive = User.objects.create_user(
            username='mfa_inactive', email='mfa_inactive@sydney.edu.au', is_active=False,
        )

    def post(self, endpoint, payload):
        return self.client.post(
            reverse(f'totp:{endpoint}'), payload, content_type='application/json',
        )

    def test_generate_resolves_username_and_email_case_insensitively(self):
        for identifier in ('MFA_READER', 'MFA_READER@SYDNEY.EDU.AU'):
            with self.subTest(identifier=identifier):
                response = self.post('generate', {'identifier': identifier})
                self.assertEqual(response.status_code, 200)
                device = TOTPDevice.objects.get(user=self.user)
                self.assertEqual(response.json()['user_id'], self.user.pk)
                self.assertEqual(response.json()['secret'], device.secret)
                self.assertEqual(TOTPDevice.objects.count(), 1)
                self.assertNotIn('_auth_user_id', self.client.session)

    def test_unknown_identifier_cannot_generate_or_verify_device(self):
        for endpoint in ('generate', 'verify'):
            with self.subTest(endpoint=endpoint):
                response = self.post(endpoint, {
                    'identifier': 'missing@sydney.edu.au', 'token': '123456',
                })
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()['identifier'], [
                    'No active user found with this username or email.',
                ])
                self.assertFalse(TOTPDevice.objects.exists())
                self.assertNotIn('_auth_user_id', self.client.session)

    def test_inactive_accounts_are_rejected_by_id_username_and_email(self):
        device = TOTPDevice.create_or_regenerate(self.inactive)
        for endpoint in ('generate', 'verify'):
            for identity in (
                {'user_id': self.inactive.pk},
                {'identifier': self.inactive.username},
                {'identifier': self.inactive.email.upper()},
            ):
                with self.subTest(endpoint=endpoint, identity=identity):
                    response = self.post(endpoint, {**identity, 'token': device.generate_token()})
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(next(iter(identity)), response.json())
                    device.refresh_from_db()
                    self.assertFalse(device.is_confirmed)
                    self.assertIsNone(device.last_verified_step)
                    self.assertIsNone(device.last_used_at)
                    self.assertEqual(TOTPDevice.objects.count(), 1)
                    self.assertNotIn('_auth_user_id', self.client.session)

    def test_verify_unknown_user_id_does_not_create_session(self):
        response = self.post('verify', {'user_id': self.inactive.pk + 1000, 'token': '123456'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['user_id'], ['No active user found with this ID.'])
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_verify_requires_an_identity_before_login(self):
        for identity in ({}, {'identifier': ''}):
            with self.subTest(identity=identity):
                response = self.post('verify', {**identity, 'token': '123456'})
                self.assertEqual(response.status_code, 400)
                self.assertIn('user_id', response.json())
                self.assertNotIn('_auth_user_id', self.client.session)

    def test_verify_resolves_case_insensitive_username_and_email(self):
        device = TOTPDevice.create_or_regenerate(self.user)
        for identifier in (self.user.username.upper(), self.user.email.upper()):
            with self.subTest(identifier=identifier):
                response = self.post('verify', {
                    'identifier': identifier, 'token': device.generate_token(),
                })
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()['verified'])
                self.assertEqual(response.json()['user']['id'], self.user.pk)
                self.assertEqual(self.client.session['_auth_user_id'], str(self.user.pk))
                device.refresh_from_db()
                self.assertTrue(device.is_confirmed)
                self.assertIsNotNone(device.last_verified_step)
                self.assertIsNotNone(device.last_used_at)
                self.client.logout()
                # Reset replay state so each lookup is tested with a fresh login.
                device.last_verified_step = None
                device.save(update_fields=['last_verified_step'])

    def test_authenticated_user_can_verify_without_repeating_identity(self):
        device = TOTPDevice.create_or_regenerate(self.user)
        self.client.force_login(self.user)
        response = self.post('verify', {'token': device.generate_token()})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['user']['id'], self.user.pk)
        device.refresh_from_db()
        self.assertTrue(device.is_confirmed)

    def test_formatted_six_digit_token_is_normalized_and_verified(self):
        device = TOTPDevice.create_or_regenerate(self.user)
        token = device.generate_token()
        response = self.post('verify', {
            'user_id': self.user.pk, 'token': f' {token[:3]} - {token[3:]} ',
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['verified'])
        self.assertEqual(self.client.session['_auth_user_id'], str(self.user.pk))

    def test_malformed_tokens_do_not_confirm_device_or_create_session(self):
        device = TOTPDevice.create_or_regenerate(self.user)
        for token in ('abcdef', '123-45', '1234567', '', None):
            with self.subTest(token=token):
                response = self.post('verify', {'user_id': self.user.pk, 'token': token})
                self.assertEqual(response.status_code, 400)
                self.assertIn('token', response.json())
                device.refresh_from_db()
                self.assertFalse(device.is_confirmed)
                self.assertIsNone(device.last_used_at)
                self.assertIsNone(device.last_verified_step)
                self.assertNotIn('_auth_user_id', self.client.session)

    def test_missing_token_returns_field_error(self):
        response = self.post('verify', {'user_id': self.user.pk})
        self.assertEqual(response.status_code, 400)
        self.assertIn('token', response.json())
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_disabling_absent_device_is_idempotent(self):
        self.client.force_login(self.user)
        for _ in range(2):
            response = self.post('disable', {})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {'detail': 'TOTP MFA was not enabled.'})
            self.assertFalse(TOTPDevice.objects.exists())

    def test_anonymous_request_cannot_disable_existing_device(self):
        device = TOTPDevice.create_or_regenerate(self.user)
        response = self.post('disable', {})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(TOTPDevice.objects.filter(pk=device.pk).exists())

