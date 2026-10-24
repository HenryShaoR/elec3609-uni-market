from unittest.mock import patch
from botocore.exceptions import ClientError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.contrib.auth import get_user_model

User = get_user_model()

def make_user(username):
    return User.objects.create_user(
        username=username, email=f'{username}@sydney.edu.au', password='Market!2026'
    )

class StorageTests(TestCase):
    def setUp(self):
        self.user = make_user('tester')
        self.presigned_url = reverse('storage:presigned-url')
        self.delete_url = reverse('storage:delete-file')

    def test_presigned_url_requires_authentication(self):
        res = self.client.post(self.presigned_url, {'filename': 'test.webp', 'content_type': 'image/webp'})
        self.assertEqual(res.status_code, 403)

    def test_presigned_url_requires_filename_and_content_type(self):
        self.client.force_login(self.user)
        res = self.client.post(self.presigned_url, {'filename': 'test.webp'})
        self.assertEqual(res.status_code, 400)
        self.assertIn('required', res.json()['detail'])

    @override_settings(AWS_STORAGE_BUCKET_NAME='test-bucket')
    @patch('boto3.client')
    def test_generates_presigned_url_successfully(self, mock_boto3):
        mock_s3 = mock_boto3.return_value
        mock_s3.generate_presigned_url.return_value = 'https://fake-s3-url.com/put'

        self.client.force_login(self.user)
        res = self.client.post(self.presigned_url, {'filename': 'abc.webp', 'content_type': 'image/webp'})
        
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['url'], 'https://fake-s3-url.com/put')
        self.assertEqual(data['key'], 'products/abc.webp')
        
        mock_boto3.assert_called_once()
        mock_s3.generate_presigned_url.assert_called_once_with(
            'put_object',
            Params={
                'Bucket': 'test-bucket',
                'Key': 'products/abc.webp',
                'ContentType': 'image/webp'
            },
            ExpiresIn=3600
        )

    def test_delete_requires_authentication(self):
        res = self.client.post(self.delete_url, {'key': 'products/abc.webp'})
        self.assertEqual(res.status_code, 403)

    def test_delete_requires_key(self):
        self.client.force_login(self.user)
        res = self.client.post(self.delete_url, {})
        self.assertEqual(res.status_code, 400)
        self.assertIn('key is required', res.json()['detail'])

    @override_settings(AWS_STORAGE_BUCKET_NAME='test-bucket')
    @patch('boto3.client')
    def test_deletes_file_successfully(self, mock_boto3):
        mock_s3 = mock_boto3.return_value

        self.client.force_login(self.user)
        res = self.client.post(self.delete_url, {'key': 'products/abc.webp'})
        
        self.assertEqual(res.status_code, 204)
        
        mock_boto3.assert_called_once()
        mock_s3.delete_object.assert_called_once_with(
            Bucket='test-bucket',
            Key='products/abc.webp'
        )

    @override_settings(AWS_STORAGE_BUCKET_NAME='test-bucket')
    @patch('storage.views.get_s3_client')
    def test_presigning_failure_returns_safe_error_without_upload_url(self, get_client):
        error = ClientError({
            'Error': {'Code': 'AccessDenied', 'Message': 'Private provider diagnostic'},
        }, 'PutObject')
        get_client.return_value.generate_presigned_url.side_effect = error
        self.client.force_login(self.user)

        with self.assertLogs('storage.views', level='ERROR') as logs:
            response = self.client.post(self.presigned_url, {
                'filename': 'book.webp', 'content_type': 'image/webp',
            })

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {
            'detail': 'Unexpected error generating presigned URL',
        })
        self.assertIn('AccessDenied', logs.output[0])
        self.assertNotIn('Private provider diagnostic', response.content.decode())
        get_client.return_value.generate_presigned_url.assert_called_once_with(
            'put_object', Params={
                'Bucket': 'test-bucket', 'Key': 'products/book.webp', 'ContentType': 'image/webp',
            }, ExpiresIn=3600,
        )

    @override_settings(AWS_STORAGE_BUCKET_NAME='test-bucket')
    @patch('storage.views.get_s3_client')
    def test_delete_failure_is_not_reported_as_success(self, get_client):
        get_client.return_value.delete_object.side_effect = ClientError({
            'Error': {'Code': 'ServiceUnavailable', 'Message': 'Private provider diagnostic'},
        }, 'DeleteObject')
        self.client.force_login(self.user)

        with self.assertLogs('storage.views', level='ERROR') as logs:
            response = self.client.post(self.delete_url, {'key': 'products/book.webp'})

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {'detail': 'Unexpected error deleting file'})
        self.assertIn('ServiceUnavailable', logs.output[0])
        self.assertNotIn('Private provider diagnostic', response.content.decode())
        get_client.return_value.delete_object.assert_called_once_with(
            Bucket='test-bucket', Key='products/book.webp',
        )

    @patch('storage.views.get_s3_client')
    def test_invalid_requests_never_contact_storage(self, get_client):
        self.client.force_login(self.user)
        for url, payload in (
            (self.presigned_url, {}),
            (self.presigned_url, {'filename': '', 'content_type': 'image/webp'}),
            (self.presigned_url, {'filename': 'book.webp', 'content_type': ''}),
            (self.delete_url, {'key': ''}),
        ):
            with self.subTest(url=url, payload=payload):
                response = self.client.post(url, payload)
                self.assertEqual(response.status_code, 400)
                get_client.assert_not_called()

    @override_settings(AWS_STORAGE_BUCKET_NAME='test-bucket')
    @patch('storage.views.get_s3_client')
    def test_custom_upload_prefix_is_used_for_the_signed_key(self, get_client):
        get_client.return_value.generate_presigned_url.return_value = 'https://storage.test/upload'
        self.client.force_login(self.user)
        response = self.client.post(self.presigned_url, {
            'filename': 'avatar.png', 'content_type': 'image/png', 'prefix': 'avatars',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            'url': 'https://storage.test/upload', 'key': 'avatars/avatar.png',
        })
        get_client.return_value.generate_presigned_url.assert_called_once_with(
            'put_object', Params={
                'Bucket': 'test-bucket', 'Key': 'avatars/avatar.png', 'ContentType': 'image/png',
            }, ExpiresIn=3600,
        )
