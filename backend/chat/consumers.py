import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.db.models import Q
from .models import Conversation, Message
from .serializers import MessageSerializer
from .offers import create_offer
from rest_framework.exceptions import ValidationError

class NotificationConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope['user']

        if not self.user.is_authenticated:
            await self.close()
            return

        # All of a user's open connections receive the same chat and badge events.
        self.room_group_name = f'user_{self.user.id}'

        # Join room group
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )

        await self.accept()

    async def disconnect(self, close_code):
        # Leave room group
        if hasattr(self, 'room_group_name'):
            await self.channel_layer.group_discard(
                self.room_group_name,
                self.channel_name
            )

    # Receive message from WebSocket
    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except (ValueError, TypeError):
            return
        if not isinstance(data, dict):
            return
        msg_type = data.get('type')
        if msg_type == 'create_offer':
            conversation_id = data.get('conversation_id')
            try:
                if not isinstance(conversation_id, int) or isinstance(conversation_id, bool):
                    raise ValidationError('A valid conversation is required.')
                serialized_msg, buyer_id = await database_sync_to_async(create_offer)(
                    self.user, conversation_id, data,
                )
            except ValidationError as error:
                await self.send(text_data=json.dumps({
                    'type': 'offer_error', 'conversation_id': conversation_id,
                    'errors': error.detail,
                }))
                return
            payload = {
                'type': 'chat_message', 'message': serialized_msg,
                'conversation_id': conversation_id,
            }
            for user_id in (self.user.id, buyer_id):
                await self.channel_layer.group_send(f'user_{user_id}', payload)
            return
        if msg_type == 'mark_read':
            conversation_id = data.get('conversation_id')
            if not conversation_id:
                return
            # Read receipts require membership, just like sending a message.
            is_participant, other_user_id = await self.verify_participant(conversation_id, self.user)
            if not is_participant:
                return
            read_count = await self.mark_conversation_read(conversation_id, self.user)
            if other_user_id:
                await self.channel_layer.group_send(
                    f'user_{other_user_id}',
                    {
                        'type': 'chat_read_receipt',
                        'conversation_id': conversation_id,
                        'read_count': read_count,
                    }
                )
            return

        message_text = data.get('message')
        message_type = data.get('message_type', 'text')
        if message_type not in (Message.Type.TEXT, Message.Type.IMAGE) or self.user.is_staff:
            return
        conversation_id = data.get('conversation_id')

        if not message_text or not conversation_id:
            return

        is_participant, other_user_id = await self.verify_participant(conversation_id, self.user)
        if not is_participant:
            return

        # Save message to database
        saved_message = await self.save_message(conversation_id, self.user, message_text, message_type)
        
        # Serialize the message
        serialized_msg = await self.serialize_message(saved_message)

        payload = {
            'type': 'chat_message',
            'message': serialized_msg,
            'conversation_id': conversation_id,
        }

        # Send message to my own group
        await self.channel_layer.group_send(
            self.room_group_name,
            payload
        )
        
        # Send message to the other user's group
        if other_user_id and other_user_id != self.user.id:
            await self.channel_layer.group_send(
                f'user_{other_user_id}',
                payload
            )

    # Receive message from room group
    async def chat_message(self, event):
        message = event['message']
        conversation_id = event['conversation_id']

        # Send message to WebSocket
        await self.send(text_data=json.dumps({
            'type': 'chat_message',
            'conversation_id': conversation_id,
            'message': message
        }))

    async def chat_read_receipt(self, event):
        await self.send(text_data=json.dumps({
            'type': 'chat_read_receipt',
            'conversation_id': event['conversation_id'],
            'read_count': event['read_count']
        }))

    async def chat_offer_updated(self, event):
        await self.send(text_data=json.dumps({
            'type': 'chat_offer_updated',
            'conversation_id': event['conversation_id'],
            'message': event['message'],
        }))

    async def badge_update(self, event):
        await self.send(text_data=json.dumps({
            'type': 'badge_update'
        }))

    async def order_updated(self, event):
        await self.send(text_data=json.dumps({
            'type': 'order_updated',
            'order_number': event['order_number'],
        }))

    @database_sync_to_async
    def verify_participant(self, conversation_id, user):
        try:
            conv = Conversation.objects.select_related('buyer', 'product__seller').get(id=conversation_id)
            if conv.buyer == user:
                return True, conv.product.seller.id
            elif conv.product.seller == user:
                return True, conv.buyer.id
            return False, None
        except Conversation.DoesNotExist:
            return False, None

    @database_sync_to_async
    def save_message(self, conversation_id, user, text, msg_type):
        conversation = Conversation.objects.get(id=conversation_id)
        msg = Message.objects.create(
            conversation=conversation,
            sender=user,
            text=text,
            type=msg_type
        )
        # Sending marks the current message history as read for the sender only.
        total_messages = conversation.messages.count()
        if user == conversation.buyer:
            conversation.buyer_read_count = total_messages
        elif user == conversation.product.seller:
            conversation.seller_read_count = total_messages
            
        conversation.save()  # update updated_at and read_count
        return msg

    @database_sync_to_async
    def serialize_message(self, msg):
        return MessageSerializer(msg).data

    @database_sync_to_async
    def mark_conversation_read(self, conversation_id, user):
        conversation = Conversation.objects.get(id=conversation_id)
        total = conversation.messages.count()
        if user == conversation.buyer:
            conversation.buyer_read_count = total
        elif user == conversation.product.seller:
            conversation.seller_read_count = total
        conversation.save(update_fields=['buyer_read_count', 'seller_read_count'])
        return total
