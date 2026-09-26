from unittest.mock import patch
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
