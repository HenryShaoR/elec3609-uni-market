from decimal import Decimal

from django.db.models import Sum
from rest_framework import serializers

from accounts.models import Rating
from catalog.serializers import ProductListSerializer, SellerSerializer

from .models import Order


class OrderRatingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Rating
        fields = ['id', 'score', 'comment', 'created_at']


class OrderSerializer(serializers.ModelSerializer):
    product = ProductListSerializer(read_only=True)
    buyer = SellerSerializer(read_only=True)
    seller = SellerSerializer(read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)
    total = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    seconds_remaining = serializers.IntegerField(read_only=True)
    completion_seconds_remaining = serializers.IntegerField(read_only=True, allow_null=True)
    role = serializers.SerializerMethodField()
    rating = OrderRatingSerializer(read_only=True)
    refunded_amount = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            'id', 'number', 'status', 'status_label', 'product', 'buyer', 'seller',
            'price', 'delivery_fee', 'total', 'created_at', 'expires_at', 'closed_at',
            'seconds_remaining', 'role', 'shipping_address', 'rating',
            'paid_at', 'completion_due_at', 'completion_remaining',
            'completion_paused_at', 'completion_seconds_remaining',
            'refunded_amount',
        ]

    def get_refunded_amount(self, order):
        from payments.models import Transaction

        # The transaction's one-to-one order link is reserved for earnings.
        # Ticket refunds record the order number in their description; match
        # its exact prefix and recipient to include existing refund records.
        amount = Transaction.objects.filter(
            user_id=order.buyer_id,
            type=Transaction.TransactionType.REFUND,
            description__startswith=f'Refund for order {order.number} (',
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        return f'{amount:.2f}'

    def get_role(self, order):
        request = self.context.get('request')
        viewer = getattr(request, 'user', None)
        return 'buyer' if viewer is not None and order.buyer_id == viewer.id else 'seller'


class ReservationSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    is_delivery = serializers.BooleanField(required=False, allow_null=True, default=None)
    offer_id = serializers.IntegerField(required=False, min_value=1)


class RatingCreateUpdateSerializer(serializers.Serializer):
    score = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True, default='')
