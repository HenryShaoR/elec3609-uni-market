from decimal import Decimal, InvalidOperation

from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import Category, Product, ProductImage, Tag
from .permissions import CanListProducts, IsSellerOrReadOnly
from .serializers import (
    CategorySerializer,
    ProductImageSerializer,
    ProductListSerializer,
    ProductSerializer,
    TagSerializer,
)

SORTS = {
    'new': '-created_at',
    'old': 'created_at',
    'asc': 'price',
    'desc': '-price',
}


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [AllowAny]
    pagination_class = None


class TagViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class ProductViewSet(viewsets.ModelViewSet):
    permission_classes = [CanListProducts, IsSellerOrReadOnly]

    def get_serializer_class(self):
        if self.action == 'list':
            return ProductListSerializer
        return ProductSerializer

    def get_queryset(self):
        products = (
            Product.objects.select_related('seller', 'category')
            .prefetch_related('tags', 'images')
        )
        if self.action != 'list':
            return products

        params = self.request.query_params

        keyword = params.get('q', '').strip()
        if keyword:
            products = products.filter(
                Q(title__icontains=keyword) | Q(description__icontains=keyword)
            )

        category = params.get('category', '').strip()
        if category:
            products = products.filter(category__slug=category)

        condition = params.get('condition', '').strip()
        if condition:
            products = products.filter(condition=condition)

        tag = params.get('tag', '').strip()
        if tag:
            products = products.filter(tags__slug=tag)

        state = params.get('status', '').strip()
        if state:
            products = products.filter(status=state)

        for name, lookup in (('min_price', 'price__gte'), ('max_price', 'price__lte')):
            raw = params.get(name, '').strip()
            if raw:
                try:
                    products = products.filter(**{lookup: Decimal(raw)})
                except InvalidOperation:
                    pass

        seller = params.get('seller', '').strip()
        if seller:
            products = products.filter(seller__username__iexact=seller)

        return products.order_by(SORTS.get(params.get('sort'), '-created_at')).distinct()

    def destroy(self, request, *args, **kwargs):
        product = self.get_object()
        if product.status == Product.Status.SOLD:
            return Response(
                {'detail': 'A sold listing cannot be deleted.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'], url_path='images')
    def upload_image(self, request, pk=None):
        product = self.get_object()
        self.check_object_permissions(request, product)
        serializer = ProductImageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        image = ProductImage.objects.create(product=product, **serializer.validated_data)
        return Response(
            ProductImageSerializer(image).data, status=status.HTTP_201_CREATED
        )
