from django.db import transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.models import Rating
from .models import Order, ReservationError
from .permissions import CanReserve
from .serializers import (
    OrderSerializer,
    RatingCreateUpdateSerializer,
    ReservationSerializer,
)

ROLES = {'buyer', 'seller'}


class OrderViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = OrderSerializer
    permission_classes = [CanReserve]
    lookup_field = 'number'
    lookup_value_regex = '[A-Za-z0-9-]+'
    pagination_class = None
    throttle_scope = 'reserve'

    def get_throttles(self):
        if self.action != 'create':
            return []
        return super().get_throttles()

    def get_queryset(self):
        Order.objects.release_expired()
        user = self.request.user
        base = Order.objects.select_related(
            'product', 'product__category', 'product__seller', 'buyer', 'seller', 'rating'
        ).prefetch_related('product__images')

        # Every role filter stays scoped to the requesting user's own orders.
        role = self.request.query_params.get('role', '').strip()
        if role == 'buyer':
            return base.filter(buyer=user)
        if role == 'seller':
            return base.filter(seller=user)
        return base.for_user(user)

    def create(self, request, *args, **kwargs):
        payload = ReservationSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            order = Order.place(
                request.user, 
                payload.validated_data['product_id'],
                is_delivery=payload.validated_data.get('is_delivery'),
                offer_id=payload.validated_data.get('offer_id'),
            )
        except ReservationError as failure:
            return Response(
                {'detail': str(failure), 'reason': failure.reason},
                status=status.HTTP_409_CONFLICT,
            )
        body = self.get_serializer(order).data
        return Response(body, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def cancel(self, request, number=None):
        order = self.get_object()
        try:
            order.cancel(request.user)
        except ReservationError as failure:
            return Response({'detail': str(failure)}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=['post'])
    def complete(self, request, number=None):
        order = self.get_object()
        try:
            order.complete(request.user)
        except ReservationError as failure:
            return Response({'detail': str(failure)}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=['post'])
    def rate(self, request, number=None):
        order = self.get_object()
        if request.user.id != order.buyer_id:
            return Response(
                {'detail': 'Only the buyer can rate this seller.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        if order.status not in (Order.Status.COMPLETED, Order.Status.REFUNDED):
            return Response(
                {'detail': 'You can only rate after the order is completed or refunded.'},
                status=status.HTTP_409_CONFLICT,
            )

        payload = RatingCreateUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        score = payload.validated_data['score']
        comment = payload.validated_data.get('comment', '').strip()

        # Rating again edits the review for this order rather than adding another.
        with transaction.atomic():
            Rating.objects.update_or_create(
                order=order,
                defaults={
                    'subject_id': order.seller_id,
                    'rater_id': order.buyer_id,
                    'score': score,
                    'comment': comment,
                },
            )
            seller = order.seller
            if hasattr(seller, '_rating_summary'):
                delattr(seller, '_rating_summary')

        refreshed = self.get_queryset().get(pk=order.pk)
        return Response(self.get_serializer(refreshed).data)

    @action(detail=False, url_path='open-count')
    def open_count(self, request):
        counts = self.get_queryset().open()
        buyer = counts.filter(buyer=request.user).count()
        seller = counts.filter(seller=request.user).count()
        return Response({'buyer': buyer, 'seller': seller, 'count': buyer + seller})
