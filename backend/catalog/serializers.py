import uuid
import boto3
from django.conf import settings
from django.utils.text import slugify
from rest_framework import serializers

from accounts.models import Rating
from orders.models import Order

from .models import Category, Product, ProductImage, SavedProduct, Tag

def get_s3_url(key):
    s3 = boto3.client(
        's3',
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_S3_REGION_NAME,
        endpoint_url=settings.AWS_S3_ENDPOINT_URL
    )
    return s3.generate_presigned_url(
        'get_object',
        Params={
            'Bucket': settings.AWS_STORAGE_BUCKET_NAME,
            'Key': key
        },
        ExpiresIn=3600
    )


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ['id', 'name', 'slug']


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'name', 'slug']


class ProductImageSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ['id', 'image', 'position', 'url']

    def get_url(self, obj):
        return get_s3_url(obj.image) if obj.image else None


class SellerSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    display_name = serializers.CharField()


class SellerDetailSerializer(SellerSerializer):
    date_joined = serializers.DateTimeField(read_only=True)
    sold_count = serializers.IntegerField(read_only=True)
    rating_average = serializers.SerializerMethodField()
    rating_count = serializers.SerializerMethodField()

    def get_rating_average(self, seller):
        return seller.rating_summary['average']

    def get_rating_count(self, seller):
        return seller.rating_summary['count']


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
        return get_s3_url(image.image)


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
    tag_names = serializers.ListField(
        child=serializers.CharField(max_length=40),
        write_only=True,
        required=False,
    )
    images = ProductImageSerializer(many=True, required=False)
    is_mine = serializers.SerializerMethodField()
    is_saved = serializers.SerializerMethodField()
    my_order = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id', 'title', 'description', 'price', 'condition', 'status',
            'category', 'category_id', 'tags', 'tag_ids', 'tag_names', 'images',
            'allows_pickup', 'allows_delivery', 'delivery_fee',
            'seller', 'is_mine', 'is_saved', 'my_order',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['seller', 'created_at', 'updated_at']

    def to_internal_value(self, data):
        # Normalize either tag payload shape into the writable name list.
        if isinstance(data, dict) and 'tags' in data and 'tag_names' not in data:
            data = data.copy()
            raw_tags = data['tags']
            if isinstance(raw_tags, list):
                names = []
                for item in raw_tags:
                    if isinstance(item, str):
                        names.append(item)
                    elif isinstance(item, dict) and 'name' in item:
                        names.append(str(item['name']))
                data['tag_names'] = names
        return super().to_internal_value(data)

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

    def validate_tag_names(self, value):
        if len(value) > 10:
            raise serializers.ValidationError('You cannot add more than 10 tags.')
        cleaned = []
        seen = set()
        for name in value:
            trimmed = name.strip()
            if not trimmed:
                continue
            if len(trimmed) > 40:
                raise serializers.ValidationError('Tag name cannot exceed 40 characters.')
            key = trimmed.lower()
            if key not in seen:
                seen.add(key)
                cleaned.append(trimmed)
        return cleaned

    def _resolve_tags(self, tag_names):
        resolved = []
        for name in tag_names:
            name = name.strip()
            if not name:
                continue
            # Case-insensitive match on name
            tag = Tag.objects.filter(name__iexact=name).first()
            if tag:
                resolved.append(tag)
                continue

            # Check match on slug
            slug = slugify(name, allow_unicode=True) or slugify(name)
            if slug:
                tag = Tag.objects.filter(slug=slug).first()
                if tag:
                    resolved.append(tag)
                    continue
            else:
                slug = f"tag-{uuid.uuid4().hex[:8]}"

            # Ensure unique slug
            original_slug = slug
            counter = 1
            while Tag.objects.filter(slug=slug).exists():
                slug = f"{original_slug[:35]}-{counter}"
                counter += 1

            tag, _ = Tag.objects.get_or_create(name=name, defaults={'slug': slug})
            resolved.append(tag)
        return resolved

    def validate(self, attrs):
        errors = {}
        instance = self.instance

        # Validate partial updates against the saved trade settings.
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
        images_data = validated_data.pop('images', [])
        tag_names = validated_data.pop('tag_names', None)
        tags = validated_data.pop('tags', None)
        product = Product.objects.create(
            seller=self.context['request'].user, **validated_data
        )
        if tag_names is not None:
            product.tags.set(self._resolve_tags(tag_names))
        elif tags is not None:
            product.tags.set(tags)
        for img_data in images_data:
            ProductImage.objects.create(product=product, **img_data)
        return product

    def update(self, instance, validated_data):
        images_data = validated_data.pop('images', None)
        tag_names = validated_data.pop('tag_names', None)
        tags = validated_data.pop('tags', None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        if tag_names is not None:
            instance.tags.set(self._resolve_tags(tag_names))
        elif tags is not None:
            instance.tags.set(tags)
        # Omitted images keep the current set; a supplied list replaces it entirely.
        if images_data is not None:
            instance.images.all().delete()
            for img_data in images_data:
                ProductImage.objects.create(product=instance, **img_data)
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
