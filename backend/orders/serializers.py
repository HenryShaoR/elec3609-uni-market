from rest_framework import serializers

from catalog.serializers import ProductListSerializer, SellerSerializer

from .models import Order


class OrderSerializer(serializers.ModelSerializer):
    product = ProductListSerializer(read_only=True)
    buyer = SellerSerializer(read_only=True)
    seller = SellerSerializer(read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)
    total = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    seconds_remaining = serializers.IntegerField(read_only=True)
    completion_seconds_remaining = serializers.IntegerField(read_only=True, allow_null=True)
    role = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            'id', 'number', 'status', 'status_label', 'product', 'buyer', 'seller',
            'price', 'delivery_fee', 'total', 'created_at', 'expires_at', 'closed_at',
            'seconds_remaining', 'role', 'shipping_address',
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
