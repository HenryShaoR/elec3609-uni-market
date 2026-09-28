from rest_framework import serializers
from .models import Conversation, Message
from accounts.serializers import UserSerializer
from catalog.models import Product

class ConversationProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ['id', 'title', 'price', 'cover_url']
    
    cover_url = serializers.SerializerMethodField()

    def get_cover_url(self, obj):
        first_image = obj.images.first()
        if first_image and first_image.file:
            return first_image.file.url
        return None

class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ['id', 'sender', 'text', 'created_at']

class ConversationSerializer(serializers.ModelSerializer):
    product = ConversationProductSerializer(read_only=True)
    buyer = UserSerializer(read_only=True)
    seller = UserSerializer(source='product.seller', read_only=True)
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = ['id', 'product', 'buyer', 'seller', 'last_message', 'unread_count', 'updated_at', 'created_at']

    def get_last_message(self, obj):
        last_msg = obj.messages.order_by('-created_at').first()
        if last_msg:
            return last_msg.text
        return None

    def get_unread_count(self, obj):
        # We don't have read receipts implemented yet, just return 0
        return 0
