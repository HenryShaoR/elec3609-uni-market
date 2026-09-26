from rest_framework import mixins, status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from catalog.models import Product

from .models import Report
from .serializers import ReportCreateSerializer, ReportSerializer


class ReportViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = ReportSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return (
            Report.objects.filter(reporter=self.request.user)
            .select_related('product', 'product__category', 'product__seller')
            .prefetch_related('product__images')
        )

    def create(self, request, *args, **kwargs):
        payload = ReportCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data

        product = Product.objects.filter(pk=data['product_id']).first()
        if product is None:
            return Response(
                {'detail': 'That listing no longer exists.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        if product.seller_id == request.user.id:
            return Response(
                {'detail': 'You cannot report your own listing.'},
                status=status.HTTP_409_CONFLICT,
            )
        if Report.objects.filter(
            reporter=request.user, product=product, status__in=Report.OPEN_STATUSES
        ).exists():
            return Response(
                {'detail': 'You have already reported this listing.'},
                status=status.HTTP_409_CONFLICT,
            )

        report = Report.objects.create(
            reporter=request.user,
            product=product,
            reason=data['reason'],
            detail=data.get('detail', ''),
        )
        return Response(
            self.get_serializer(report).data, status=status.HTTP_201_CREATED
        )
