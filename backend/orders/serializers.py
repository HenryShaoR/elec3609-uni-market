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

    class Meta:
        model = Order
        fields = [
            'id', 'number', 'status', 'status_label', 'product', 'buyer', 'seller',
            'price', 'delivery_fee', 'total', 'created_at', 'expires_at', 'closed_at',
            'seconds_remaining', 'role', 'shipping_address', 'rating',
            'paid_at', 'completion_due_at', 'completion_remaining',
            'completion_paused_at', 'completion_seconds_remaining',
        ]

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
