from decimal import ROUND_CEILING, Decimal, InvalidOperation

from django.db.models import Max, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from orders.models import Order

from .models import Category, Product, ProductImage, SavedProduct, Tag
from .permissions import CanListProducts, IsSellerOrReadOnly
from .serializers import (
    BulkUnsaveSerializer,
    CategorySerializer,
    SaveProductSerializer,
    SavedProductSerializer,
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
        Order.objects.release_expired()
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

        categories = [
            slug.strip() for slug in params.get('category', '').split(',') if slug.strip()
        ]
        if categories:
            products = products.filter(category__slug__in=categories)

        condition = params.get('condition', '').strip()
        if condition:
            products = products.filter(condition=condition)

        tag = params.get('tag', '').strip()
        if tag:
            products = products.filter(tags__slug=tag)

        state = params.get('status', '').strip()
        products = products.filter(status=state or Product.Status.AVAILABLE)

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
        if product.orders.filter(status='pending').exists():
            return Response(
                {
                    'detail': (
                        'A buyer is part-way through paying for this listing. '
                        'Cancel that order first.'
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )
        product.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=['get'], permission_classes=[AllowAny])
    def meta(self, request):
        highest = Product.objects.aggregate(top=Max('price'))['top'] or Decimal(0)
        steps = (highest / 50).to_integral_value(rounding=ROUND_CEILING)
        ceiling = max(int(steps) * 50, 50)
        return Response({
            'price_ceiling': ceiling,
            'conditions': [
                {'value': value, 'label': label}
                for value, label in Product.Condition.choices
            ],
            'statuses': [
                {'value': value, 'label': label}
                for value, label in Product.Status.choices
            ],
            'sorts': [
                {'value': 'new', 'label': 'Newest'},
                {'value': 'asc', 'label': 'Price: low to high'},
                {'value': 'desc', 'label': 'Price: high to low'},
            ],
            'page_size': 12,
        })

    @action(detail=True, methods=['post'], url_path='images')
    def upload_image(self, request, pk=None):
        product = self.get_object()
        self.check_object_permissions(request, product)
        serializer = ProductImageSerializer(
            data=request.data, context={'product': product}
        )
        serializer.is_valid(raise_exception=True)
        image = ProductImage.objects.create(product=product, **serializer.validated_data)
        return Response(
            ProductImageSerializer(image).data, status=status.HTTP_201_CREATED
        )

    @action(detail=False, methods=['post'], url_path='presigned-url')
    def presigned_url(self, request):
        filename = request.data.get('filename')
        content_type = request.data.get('content_type')
        if not filename or not content_type:
            return Response({'detail': 'filename and content_type are required'}, status=status.HTTP_400_BAD_REQUEST)

        import boto3
        from django.conf import settings
        import uuid

        try:
            s3 = boto3.client(
                's3',
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_S3_REGION_NAME,
                endpoint_url=settings.AWS_S3_ENDPOINT_URL
            )

            key = f"products/{filename}"

            url = s3.generate_presigned_url(
                'put_object',
                Params={
                    'Bucket': settings.AWS_STORAGE_BUCKET_NAME,
                    'Key': key,
                    'ContentType': content_type
                },
                ExpiresIn=3600
            )
            return Response({'url': url, 'key': key})
        except Exception as e:
            return Response({'detail': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class SavedProductViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = SavedProductSerializer
    lookup_field = 'product_id'
    lookup_url_kwarg = 'product_id'
    pagination_class = None

    def get_queryset(self):
        return (
            SavedProduct.objects.filter(user=self.request.user, product__is_deleted=False)
            .select_related('product__seller', 'product__category')
            .prefetch_related('product__images')
        )

    def create(self, request, *args, **kwargs):
        serializer = SaveProductSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.validated_data['product']

        entry, created = SavedProduct.objects.get_or_create(
            user=request.user, product=product
        )
        return Response(
            SavedProductSerializer(entry, context={'request': request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=False, methods=['get'])
    def count(self, request):
        return Response({'count': self.get_queryset().count()})

    @action(detail=False, methods=['post'], url_path='bulk-remove')
    def bulk_remove(self, request):
        serializer = BulkUnsaveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        removed, _ = SavedProduct.objects.filter(
            user=request.user, product_id__in=serializer.validated_data['product_ids']
        ).delete()

        return Response({'removed': removed, 'count': self.get_queryset().count()})
