from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from catalog.models import Product
from .models import Conversation, Message, Offer
from .serializers import MessageSerializer, OfferCreateSerializer


def create_offer(user, conversation_id, data):
    payload = OfferCreateSerializer(data=data)
    payload.is_valid(raise_exception=True)
    with transaction.atomic():
        conversation = Conversation.objects.select_related('product').filter(pk=conversation_id).first()
        if not conversation or user.is_staff or conversation.product.seller_id != user.id or not user.can_trade:
            raise ValidationError('Only the seller can send a personalised offer in this chat.')
        product = Product.all_objects.select_for_update().get(pk=conversation.product_id)
        if product.is_deleted or product.status != Product.Status.AVAILABLE:
            raise ValidationError('This listing is no longer available.')
        price = payload.validated_data['price']
        if price > product.price:
            raise ValidationError('The offer price cannot exceed the original price.')
        message = Message.objects.create(
            conversation=conversation, sender=user, type=Message.Type.OFFER,
            text=f'Personalised offer: ${price:.2f}',
        )
        Offer.objects.create(
            message=message, price=price, original_price=product.price,
            expires_at=timezone.now() + timedelta(minutes=30),
        )
        conversation.seller_read_count = conversation.messages.count()
        conversation.save()
        return MessageSerializer(message).data, conversation.buyer_id


def broadcast_offer_update(offer):
    conversation = offer.message.conversation
    payload = {
        'type': 'chat_offer_updated', 'conversation_id': conversation.pk,
        'message': MessageSerializer(offer.message).data,
    }
    for user_id in (conversation.buyer_id, conversation.product.seller_id):
        async_to_sync(get_channel_layer().group_send)(f'user_{user_id}', payload)
