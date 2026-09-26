from django.conf import settings
from rest_framework import serializers

from accounts.models import Rating
from orders.models import Order

from .models import Category, Product, ProductImage, SavedProduct, Tag


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'slug']


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'name', 'slug']


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ['id', 'image', 'position']

    def validate_image(self, value):
        limit = settings.PRODUCT_IMAGE_MAX_BYTES
        if value.size > limit:
            raise serializers.ValidationError(
                f'Images must be smaller than {limit // (1024 * 1024)} MB.'
            )

        content_type = getattr(value, 'content_type', '') or ''
        allowed = settings.PRODUCT_IMAGE_TYPES
        if content_type not in allowed:
            readable = ', '.join(kind.split('/')[-1].upper() for kind in allowed)
            raise serializers.ValidationError(f'Upload one of: {readable}.')
        return value

    def validate(self, attrs):
        product = self.context.get('product')
        limit = settings.PRODUCT_IMAGE_MAX_COUNT
        if product is not None and product.images.count() >= limit:
            raise serializers.ValidationError(
                {'image': [f'A listing can have at most {limit} images.']}
            )
        return attrs


class SellerSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    display_name = serializers.CharField()


class SellerDetailSerializer(SellerSerializer):
    date_joined = serializers.DateTimeField(read_only=True)
    sold_count = serializers.SerializerMethodField()
    rating_average = serializers.SerializerMethodField()
    rating_count = serializers.SerializerMethodField()

    def _rating(self, seller):
        cached = getattr(seller, '_rating_summary', None)
        if cached is None:
            cached = Rating.summary_for(seller)
            seller._rating_summary = cached
        return cached

    def get_sold_count(self, seller):
        return seller.listings.filter(status=Product.Status.SOLD).count()

    def get_rating_average(self, seller):
        return self._rating(seller)['average']

    def get_rating_count(self, seller):
        return self._rating(seller)['count']


class ProductListSerializer(serializers.ModelSerializer):
    seller = SellerSerializer(read_only=True)
    category = CategorySerializer(read_only=True)
    cover = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id', 'title', 'price', 'condition', 'status',
            'category', 'seller', 'cover', 'created_at',
        ]

    def get_cover(self, product):
        image = product.images.first()
        if image is None:
            return None
        request = self.context.get('request')
        url = image.image.url
        return request.build_absolute_uri(url) if request else url


class ProductSerializer(serializers.ModelSerializer):
    seller = SellerDetailSerializer(read_only=True)
    category = CategorySerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(), source='category', write_only=True
    )
    tags = TagSerializer(many=True, read_only=True)
    tag_ids = serializers.PrimaryKeyRelatedField(
        queryset=Tag.objects.all(), source='tags', many=True,
        write_only=True, required=False,
    )
    images = ProductImageSerializer(many=True, read_only=True)
    is_mine = serializers.SerializerMethodField()
    is_saved = serializers.SerializerMethodField()
    my_order = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id', 'title', 'description', 'price', 'condition', 'status',
            'category', 'category_id', 'tags', 'tag_ids', 'images',
            'allows_pickup', 'allows_delivery', 'delivery_fee',
            'seller', 'is_mine', 'is_saved', 'my_order', 'created_at', 'updated_at',
        ]
        read_only_fields = ['seller', 'created_at', 'updated_at']

    def get_is_mine(self, product):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        return bool(user and user.is_authenticated and product.seller_id == user.id)

    def get_is_saved(self, product):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if user is None or not user.is_authenticated:
            return False
        return SavedProduct.objects.filter(user=user, product=product).exists()

    def get_my_order(self, product):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if user is None or not user.is_authenticated:
            return None
        order = (
            Order.objects.filter(
                product=product, buyer=user, status=Order.Status.PENDING
            )
            .order_by('-created_at')
            .first()
        )
        if order is None:
            return None
        return {
            'number': order.number,
            'status': order.status,
            'expires_at': order.expires_at,
            'seconds_remaining': order.seconds_remaining,
        }

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError('Price cannot be negative.')
        return value

    def validate(self, attrs):
        errors = {}
        instance = self.instance

        pickup = attrs.get(
            'allows_pickup', instance.allows_pickup if instance else True
        )
        delivery = attrs.get(
            'allows_delivery', instance.allows_delivery if instance else False
        )
        fee = attrs.get(
            'delivery_fee', instance.delivery_fee if instance else None
        )

        if not pickup and not delivery:
            errors['allows_pickup'] = ['Offer at least one trade method.']
        if fee is not None and not delivery:
            errors['delivery_fee'] = ['Only set a delivery fee when you offer delivery.']
        if delivery and fee is None:
            attrs['delivery_fee'] = 0

        if instance is not None:
            if not instance.is_editable:
                errors['status'] = ['A sold listing can no longer be edited.']
            else:
                status_change = attrs.get('status')
                if status_change is not None and status_change != instance.status:
                    Order.objects.filter(product_id=instance.id).release_expired()
                    if Order.objects.filter(
                        product_id=instance.id, status=Order.Status.PENDING
                    ).exists():
                        errors['status'] = [
                            'This listing has an active reservation. Cancel the '
                            'order first before changing its status.'
                        ]

        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def create(self, validated_data):
        tags = validated_data.pop('tags', [])
        product = Product.objects.create(
            seller=self.context['request'].user, **validated_data
        )
        product.tags.set(tags)
        return product

    def update(self, instance, validated_data):
        tags = validated_data.pop('tags', None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        if tags is not None:
            instance.tags.set(tags)
        return instance


class SavedProductSerializer(serializers.ModelSerializer):
    product = ProductListSerializer(read_only=True)

    class Meta:
        model = SavedProduct
        fields = ['id', 'product', 'created_at']


class SaveProductSerializer(serializers.Serializer):
    product_id = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(), source='product'
    )


class BulkUnsaveSerializer(serializers.Serializer):
    product_ids = serializers.ListField(
        child=serializers.IntegerField(), allow_empty=False, max_length=100
    )
