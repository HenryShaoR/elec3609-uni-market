from rest_framework import serializers

from catalog.models import Product
from orders.models import Order
from catalog.serializers import ProductImageSerializer, ProductListSerializer

from accounts.models import User
from accounts.serializers import PublicUserSerializer

from .models import PeerReviewVote, Report


class ReportedProductSerializer(ProductListSerializer):
    images = ProductImageSerializer(many=True, read_only=True)

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + [
            'description', 'is_deleted', 'removed_by', 'high_risk_at', 'images',
        ]


class ReportSerializer(serializers.ModelSerializer):
    product = ReportedProductSerializer(read_only=True)
    order_number = serializers.CharField(source='order.number', read_only=True, default=None)
    order_status = serializers.CharField(source='order.status', read_only=True, default=None)
    order_completion_due_at = serializers.DateTimeField(source='order.completion_due_at', read_only=True, default=None)
    order_completion_seconds_remaining = serializers.IntegerField(source='order.completion_seconds_remaining', read_only=True, default=None)
    reason_label = serializers.CharField(source='get_reason_display', read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Report
        fields = [
            'id', 'product', 'reason', 'reason_label', 'detail',
            'status', 'status_label', 'resolution_note',
            'created_at', 'resolved_at', 'order_number', 'order_status',
            'order_completion_due_at', 'order_completion_seconds_remaining',
        ]


class ReportCreateSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    order_number = serializers.CharField(required=False, allow_null=True)
    reason = serializers.ChoiceField(choices=Report.Reason.choices)
    detail = serializers.CharField(max_length=500, required=False, allow_blank=True)
    order_id = serializers.CharField(max_length=64, required=False, allow_null=True, allow_blank=True)

    def validate_detail(self, value):
        return value.strip()

    def validate(self, attrs):
        if attrs['reason'] == Report.Reason.OTHER and not attrs.get('detail'):
            raise serializers.ValidationError(
                {'detail': ['Tell us what is wrong when you pick "Something else".']}
            )
        return attrs


class ReporterSerializer(PublicUserSerializer):
    rating_average = serializers.SerializerMethodField()
    rating_count = serializers.SerializerMethodField()

    def get_rating_average(self, user):
        if not user:
            return None
        return user.rating_summary['average']

    def get_rating_count(self, user):
        if not user:
            return 0
        return user.rating_summary['count']


class AdminReportSerializer(ReportSerializer):
    reporter = ReporterSerializer(read_only=True)
    seller = serializers.SerializerMethodField()
    reporter_order = serializers.SerializerMethodField()
    conversation_id = serializers.SerializerMethodField()
    order = serializers.SerializerMethodField()

    class Meta(ReportSerializer.Meta):
        fields = ReportSerializer.Meta.fields + [
            'reporter', 'seller', 'reporter_order', 'conversation_id', 'order',
        ]

    def get_conversation_id(self, report):
        if hasattr(report, 'conversation_id') and report.conversation_id is not None:
            return report.conversation_id
        if not report.product_id or not report.reporter_id:
            return None
        from chat.models import Conversation
        return (
            Conversation.objects.filter(
                product_id=report.product_id,
                buyer_id=report.reporter_id,
            )
            .values_list('id', flat=True)
            .first()
        )

    def get_reporter_order(self, report):
        if report.order_id:
            return report.order.number
        if hasattr(report, 'reporter_order'):
            return report.reporter_order
        return (
            Order.objects.filter(
                product_id=report.product_id,
                buyer_id=report.reporter_id,
                status__in=[Order.Status.PAID, Order.Status.UNDER_REVIEW, Order.Status.COMPLETED, Order.Status.REFUNDED],
            )
            .values_list('number', flat=True)
            .first()
        )

    def get_order(self, report):
        if not report.product:
            return None
        orders = [
            o for o in report.product.orders.all()
            if o.status in (Order.Status.PAID, Order.Status.UNDER_REVIEW, Order.Status.COMPLETED, Order.Status.REFUNDED)
        ]
        order = report.order if report.order_id else next((o for o in orders if o.buyer_id == report.reporter_id), None)
        if not order and orders:
            order = orders[0]
        if not order:
            return None
        return {
            'id': order.id,
            'number': order.number,
            'price': str(order.price),
            'delivery_fee': str(order.delivery_fee) if order.delivery_fee is not None else '0.00',
            'total': str(order.total),
            'status': order.status,
            'buyer': {
                'id': order.buyer_id,
                'username': order.buyer.username,
                'display_name': order.buyer.display_name,
            },
        }

    def get_seller(self, report):
        seller = report.product.seller if report.product else None
        return ReporterSerializer(seller).data if seller else None


class ResolveReportSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[Report.Status.REVIEWING, Report.Status.UPHELD, Report.Status.DISMISSED]
    )
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)
    take_down = serializers.BooleanField(required=False, default=False)
    suspend_seller = serializers.BooleanField(required=False, default=False)
    refund_amount = serializers.DecimalField(
        max_digits=9, decimal_places=2, required=False, allow_null=True
    )

    def validate(self, attrs):
        if attrs['status'] != Report.Status.UPHELD and (
            attrs.get('take_down') or attrs.get('suspend_seller') or attrs.get('refund_amount')
        ):
            raise serializers.ValidationError(
                'Only an upheld report can take a listing down, suspend a seller, or issue a refund.'
            )
        if attrs.get('refund_amount') is not None and attrs['refund_amount'] <= 0:
            raise serializers.ValidationError(
                {'refund_amount': ['Refund amount must be greater than 0.']}
            )
        return attrs


class AdminUserSerializer(serializers.ModelSerializer):
    listing_count = serializers.IntegerField(read_only=True)
    report_count = serializers.IntegerField(read_only=True)
    rating_average = serializers.SerializerMethodField()
    rating_count = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'display_name', 'email', 'is_active', 'is_staff',
            'date_joined', 'listing_count', 'report_count', 'rating_average', 'rating_count',
        ]

    def get_rating_average(self, user):
        return user.rating_summary['average']

    def get_rating_count(self, user):
        return user.rating_summary['count']


class AdminProductSerializer(serializers.ModelSerializer):
    seller = ReporterSerializer(read_only=True)
    category = serializers.CharField(source='category.name', read_only=True)
    open_reports = serializers.IntegerField(read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            'id', 'title', 'price', 'status', 'category', 'seller',
            'open_reports', 'is_deleted', 'removed_by', 'high_risk_at', 'created_at',
            'description', 'condition', 'images',
        ]


class PeerReviewMessageSerializer(serializers.ModelSerializer):
    sender_role = serializers.SerializerMethodField()

    class Meta:
        from chat.models import Message
        model = Message
        fields = ['id', 'sender_role', 'type', 'text', 'created_at']

    def get_sender_role(self, message):
        buyer_id = self.context.get('buyer_id')
        if buyer_id is not None:
            return 'reporter' if message.sender_id == buyer_id else 'seller'
        if message.sender_id == message.conversation.buyer_id:
            return 'reporter'
        return 'seller'

    def to_representation(self, instance):
        from chat.models import Message
        ret = super().to_representation(instance)
        if instance.type == Message.Type.IMAGE and instance.text:
            from catalog.serializers import get_s3_url
            ret['text'] = get_s3_url(instance.text)
        return ret


class PeerReviewTicketSerializer(serializers.ModelSerializer):
    product = ReportedProductSerializer(read_only=True)
    reason_label = serializers.CharField(source='get_reason_display', read_only=True)
    conversation = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = [
            'id', 'product', 'reason', 'reason_label', 'detail', 'created_at', 'conversation',
        ]

    def get_conversation(self, report):
        if not report.product_id or not report.reporter_id:
            return None
        from chat.models import Conversation
        convo = (
            Conversation.objects.filter(
                product_id=report.product_id,
                buyer_id=report.reporter_id,
            )
            .prefetch_related('messages')
            .first()
        )
        if not convo:
            return None
        messages = convo.messages.all()
        return PeerReviewMessageSerializer(
            messages, many=True, context={'buyer_id': convo.buyer_id}
        ).data


class PeerReviewVoteCreateSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=PeerReviewVote.Decision.choices)


class PeerReviewVoteResultSerializer(serializers.Serializer):
    same_choice_pct = serializers.IntegerField()
    opposite_choice_pct = serializers.IntegerField()
    total_votes = serializers.IntegerField()
    resolved = serializers.BooleanField()
    skipped = serializers.BooleanField(required=False, default=False)
