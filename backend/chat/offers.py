from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from catalog.models import Product
from orders.models import Order
from .models import Conversation, Message, Offer
from .serializers import MessageSerializer, OfferCreateSerializer


def create_offer(user, conversation_id, data):
    payload = OfferCreateSerializer(data=data)
    payload.is_valid(raise_exception=True)
    with transaction.atomic():
        conversation = Conversation.objects.filter(pk=conversation_id).first()
        if not conversation:
            raise ValidationError('Only the seller can send a personalised offer in this chat.')
        product = Product.all_objects.select_for_update(of=('self',)).select_related('seller').get(
            pk=conversation.product_id,
        )
        # WebSocket users can outlive a suspension or a change in staff status.
        if product.seller_id != user.id or product.seller.is_staff or not product.seller.can_trade:
            raise ValidationError('Only the seller can send a personalised offer in this chat.')
        if Order.objects.filter(product=product).release_expired():
            product.refresh_from_db(fields=['status'])
        conversation.product = product
        if product.is_deleted or product.status != Product.Status.AVAILABLE:
            raise ValidationError('This listing is no longer available.')
        price = payload.validated_data['price']
        if price > product.price:
            raise ValidationError('The offer price cannot exceed the original price.')
        # Sending an offer records the price; acceptance reserves the listing later.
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
