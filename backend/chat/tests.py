from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from decimal import Decimal
from unittest.mock import patch

from accounts.models import User
from catalog.models import Category, Product
from .models import Conversation, Message

def make_user(username):
    user = User.objects.create_user(
        username=username, email=f'{username}@sydney.edu.au', password='Market!2026'
    )
    return user

def category(name):
    return Category.objects.get_or_create(name=name)[0]

class StartConversationEndpointTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.buyer1 = make_user('buyer1')
        self.buyer2 = make_user('buyer2')
        self.cat = category('Textbooks')
        
        self.product = Product.objects.create(
            seller=self.seller, 
            category=self.cat, 
            title='Book',
            description='Clean copy', 
            price=Decimal('20.00'), 
            condition='good',
            allows_pickup=True, 
            allows_delivery=False, 
            status='available'
        )
        
        self.client = APIClient()
        self.url = reverse('conversation-list')

    def test_start_conversation_as_buyer(self):
        self.client.force_authenticate(user=self.buyer1)
        response = self.client.post(self.url, {'product_id': self.product.id, 'buyer_id': self.buyer1.id})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Conversation.objects.count(), 1)
        conv = Conversation.objects.first()
        self.assertEqual(conv.buyer, self.buyer1)
        self.assertEqual(conv.product, self.product)

    def test_start_conversation_as_seller_with_buyer_id(self):
        self.client.force_authenticate(user=self.seller)
        response = self.client.post(self.url, {'product_id': self.product.id, 'buyer_id': self.buyer1.id})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Conversation.objects.count(), 1)
        conv = Conversation.objects.first()
        self.assertEqual(conv.buyer, self.buyer1)
        self.assertEqual(conv.product, self.product)

    def test_start_conversation_as_seller_missing_buyer_id(self):
        self.client.force_authenticate(user=self.seller)
        response = self.client.post(self.url, {'product_id': self.product.id})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Conversation.objects.count(), 0)

    def test_start_conversation_with_self(self):
        self.client.force_authenticate(user=self.seller)
        response = self.client.post(self.url, {'product_id': self.product.id, 'buyer_id': self.seller.id})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('cannot start a conversation with yourself', response.data['error'])

    def test_start_conversation_unauthorized_buyer_id(self):
        # buyer1 trying to start conversation posing as buyer2
        self.client.force_authenticate(user=self.buyer1)
        response = self.client.post(self.url, {'product_id': self.product.id, 'buyer_id': self.buyer2.id})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Conversation.objects.count(), 0)

    def test_start_conversation_missing_product_id(self):
        self.client.force_authenticate(user=self.buyer1)
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('product_id is required', response.data['error'])

    def test_get_existing_conversation_returns_200(self):
        self.client.force_authenticate(user=self.buyer1)
        # Create
        response1 = self.client.post(self.url, {'product_id': self.product.id, 'buyer_id': self.buyer1.id})
        self.assertEqual(response1.status_code, status.HTTP_201_CREATED)
        
        # Get existing
        response2 = self.client.post(self.url, {'product_id': self.product.id, 'buyer_id': self.buyer1.id})
        self.assertEqual(response2.status_code, status.HTTP_200_OK)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(response1.data['id'], response2.data['id'])

class UnreadCountEndpointTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.buyer = make_user('buyer')
        self.cat = category('Electronics')
        
        self.product = Product.objects.create(
            seller=self.seller, 
            category=self.cat, 
            title='Phone',
            description='Like new', 
            price=Decimal('500.00'), 
            condition='like_new',
            allows_pickup=True, 
            allows_delivery=False, 
            status='available'
        )
        
        self.conv = Conversation.objects.create(product=self.product, buyer=self.buyer)
        self.client = APIClient()
        self.url = reverse('unread-count')
        self.message_url = reverse('message-list', kwargs={'pk': self.conv.id})

    def test_unread_count_initially_zero(self):
        self.client.force_authenticate(user=self.buyer)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 0)

    def test_unread_count_after_message(self):
        self.client.force_authenticate(user=self.seller)
        # Seller sends a message
        self.client.post(self.message_url, {'text': 'Hello buyer!'})
        
        # Buyer's unread count should be 1
        self.client.force_authenticate(user=self.buyer)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 1)
        
        # Seller's unread count should be 0 (they sent it)
        self.client.force_authenticate(user=self.seller)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 0)

    def test_read_receipt_on_fetch_messages(self):
        self.client.force_authenticate(user=self.seller)
        self.client.post(self.message_url, {'text': 'Hello buyer!'})
        
        self.client.force_authenticate(user=self.buyer)
        # Buyer fetches messages (auto-reads)
        response = self.client.get(self.message_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Buyer's unread count should be 0 now
        response = self.client.get(self.url)
        self.assertEqual(response.data['count'], 0)
        
        # Buyer's read_count in db should be 1
        self.conv.refresh_from_db()
        self.assertEqual(self.conv.buyer_read_count, 1)

    @patch('catalog.serializers.get_s3_url')
    def test_send_and_retrieve_image_message(self, mock_get_s3_url):
        mock_get_s3_url.return_value = 'https://fake-s3-url.com/presigned-image-key'
        
        self.client.force_authenticate(user=self.buyer)
        response = self.client.post(self.message_url, {
            'type': 'image',
            'text': 'uploads/test-image.jpg'
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['type'], 'image')
        # The serializer should have converted the text field to a presigned URL
        self.assertEqual(response.data['text'], 'https://fake-s3-url.com/presigned-image-key')
        
        # Verify the database has the raw key
        msg = Message.objects.get(id=response.data['id'])
        self.assertEqual(msg.type, 'image')
        self.assertEqual(msg.text, 'uploads/test-image.jpg')
        
        # Verify fetching messages also returns the presigned URL
        self.client.force_authenticate(user=self.seller)
        response = self.client.get(self.message_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['type'], 'image')
        self.assertEqual(response.data[0]['text'], 'https://fake-s3-url.com/presigned-image-key')

    def test_staff_can_view_conversation_messages_without_affecting_read_count(self):
        admin = User.objects.create_user(
            username='staff_admin', email='staff@sydney.edu.au', password='Market!2026', is_staff=True
        )
        Message.objects.create(conversation=self.conv, sender=self.seller, text='Hello buyer')
        self.client.force_authenticate(user=admin)
        response = self.client.get(self.message_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['text'], 'Hello buyer')
        self.conv.refresh_from_db()
        self.assertEqual(self.conv.buyer_read_count, 0)
        self.assertEqual(self.conv.seller_read_count, 0)

