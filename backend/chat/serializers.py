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
        if first_image and first_image.image:
            from catalog.serializers import get_s3_url
            return get_s3_url(first_image.image)
        return None

class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ['id', 'sender', 'type', 'text', 'created_at']
        read_only_fields = ['id', 'sender', 'created_at']

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        if instance.type == Message.Type.IMAGE and instance.text:
            from catalog.serializers import get_s3_url
            ret['text'] = get_s3_url(instance.text)
        return ret

class ConversationSerializer(serializers.ModelSerializer):
    product = ConversationProductSerializer(read_only=True)
    buyer = UserSerializer(read_only=True)
    seller = UserSerializer(source='product.seller', read_only=True)
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = ['id', 'product', 'buyer', 'seller', 'last_message', 'unread_count', 'buyer_read_count', 'seller_read_count', 'updated_at', 'created_at']

    def get_last_message(self, obj):
        last_msg = obj.messages.order_by('-created_at').first()
        if last_msg:
            return last_msg.text
        return None

    def get_unread_count(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return 0
        total = obj.messages.count()
        if request.user == obj.buyer:
            return max(0, total - obj.buyer_read_count)
        elif request.user == obj.product.seller:
            return max(0, total - obj.seller_read_count)
        return 0
