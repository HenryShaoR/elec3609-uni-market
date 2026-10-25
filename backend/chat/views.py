from rest_framework import generics, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.db.models import Q
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from core.permissions import IsNotStaff
from .models import Conversation, Message
from .serializers import ConversationSerializer, MessageSerializer
from catalog.models import Product
from orders.models import Order

class ConversationListCreateView(generics.ListCreateAPIView):
    serializer_class = ConversationSerializer
    permission_classes = [permissions.IsAuthenticated, IsNotStaff]
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        conversations = Conversation.objects.filter(
            Q(buyer=user) | Q(product__seller=user)
        ).select_related('product', 'buyer', 'product__seller')
        Order.objects.filter(product_id__in=conversations.values('product_id')).release_expired()
        return conversations

    def create(self, request, *args, **kwargs):
        product_id = request.data.get('product_id')
        buyer_id = request.data.get('buyer_id')
        
        if not product_id:
            return Response({'error': 'product_id is required'}, status=status.HTTP_400_BAD_REQUEST)
        
        if not buyer_id:
            return Response({'error': 'buyer_id is required'}, status=status.HTTP_400_BAD_REQUEST)
        
        product = get_object_or_404(Product, id=product_id)
        
        from django.contrib.auth import get_user_model
        User = get_user_model()
        buyer = get_object_or_404(User, id=buyer_id)
        
        if product.seller == buyer:
            return Response({'error': 'You cannot start a conversation with yourself.'}, status=status.HTTP_400_BAD_REQUEST)
            
        # Ensure the requester is either the buyer or the seller
        if request.user != buyer and request.user != product.seller:
            return Response({'error': 'You do not have permission to start this conversation.'}, status=status.HTTP_403_FORBIDDEN)
            
        conversation, created = Conversation.objects.get_or_create(
            product=product,
            buyer=buyer
        )
        
        serializer = self.get_serializer(conversation)
        return Response(serializer.data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

class ConversationDetailView(generics.RetrieveAPIView):
    serializer_class = ConversationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        conversations = Conversation.objects.all()
        if not user.is_staff:
            conversations = conversations.filter(Q(buyer=user) | Q(product__seller=user))
        conversations = conversations.select_related('product', 'buyer', 'product__seller')
        Order.objects.filter(product_id__in=conversations.values('product_id')).release_expired()
        return conversations

class MessageListView(generics.ListCreateAPIView):
    serializer_class = MessageSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        conversation_id = self.kwargs['pk']
        user = self.request.user
        # Verify the user is part of the conversation or is staff
        if user.is_staff:
            conversation = get_object_or_404(Conversation, id=conversation_id)
        else:
            conversation = get_object_or_404(
                Conversation.objects.filter(Q(buyer=user) | Q(product__seller=user)),
                id=conversation_id
            )
        
        Order.objects.filter(product_id=conversation.product_id).release_expired()
        messages = Message.objects.filter(conversation=conversation).select_related(
            'offer__order', 'conversation__product',
        )
        total_messages = messages.count()
        
        # Auto-mark as read
        updated = False
        if user == conversation.buyer and conversation.buyer_read_count < total_messages:
            conversation.buyer_read_count = total_messages
            updated = True
        elif user == conversation.product.seller and conversation.seller_read_count < total_messages:
            conversation.seller_read_count = total_messages
            updated = True
            
        # Notify the other participant only when the read position advances.
        if updated:
            conversation.save(update_fields=['buyer_read_count', 'seller_read_count'])
            channel_layer = get_channel_layer()
            other_user = conversation.product.seller if user == conversation.buyer else conversation.buyer
            async_to_sync(channel_layer.group_send)(
                f'user_{other_user.id}',
                {
                    'type': 'chat_read_receipt',
                    'conversation_id': conversation.id,
                    'read_count': total_messages
                }
            )
            
        return messages

    def create(self, request, *args, **kwargs):
        if getattr(request.user, 'is_staff', False):
            return Response(
                {'detail': 'Administrators cannot send chat messages.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        conversation_id = self.kwargs['pk']
        user = self.request.user
        conversation = get_object_or_404(Conversation.objects.filter(Q(buyer=user) | Q(product__seller=user)), id=conversation_id)
        serializer.save(sender=user, conversation=conversation)
        
        total_messages = conversation.messages.count()
        if user == conversation.buyer:
            conversation.buyer_read_count = total_messages
        elif user == conversation.product.seller:
            conversation.seller_read_count = total_messages
            
        # Update conversation updated_at and read counts
        conversation.save()

class UnreadCountView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        conversations = Conversation.objects.filter(Q(buyer=user) | Q(product__seller=user))
        
        unread = 0
        for conv in conversations:
            total = conv.messages.count()
            if user == conv.buyer:
                unread += max(0, total - conv.buyer_read_count)
            else:
                unread += max(0, total - conv.seller_read_count)
                
        return Response({'count': unread})
