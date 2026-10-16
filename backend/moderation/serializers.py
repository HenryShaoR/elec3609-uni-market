from rest_framework import serializers

from catalog.models import Product
from orders.models import Order
from catalog.serializers import ProductListSerializer

from accounts.models import User
from accounts.serializers import PublicUserSerializer

from .models import Report


class ReportedProductSerializer(ProductListSerializer):
    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + [
            'description', 'is_deleted', 'removed_by', 'high_risk_at',
        ]


class ReportSerializer(serializers.ModelSerializer):
    product = ReportedProductSerializer(read_only=True)
    reason_label = serializers.CharField(source='get_reason_display', read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Report
        fields = [
            'id', 'product', 'reason', 'reason_label', 'detail',
            'status', 'status_label', 'resolution_note',
            'created_at', 'resolved_at',
        ]


class ReportCreateSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    reason = serializers.ChoiceField(choices=Report.Reason.choices)
    detail = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate_detail(self, value):
        return value.strip()

    def validate(self, attrs):
        if attrs['reason'] == Report.Reason.OTHER and not attrs.get('detail'):
            raise serializers.ValidationError(
                {'detail': ['Tell us what is wrong when you pick "Something else".']}
            )
        return attrs


ReporterSerializer = PublicUserSerializer


class AdminReportSerializer(ReportSerializer):
    reporter = ReporterSerializer(read_only=True)
    seller = serializers.SerializerMethodField()
    reporter_order = serializers.SerializerMethodField()
    conversation_id = serializers.SerializerMethodField()

    class Meta(ReportSerializer.Meta):
        fields = ReportSerializer.Meta.fields + [
            'reporter', 'seller', 'reporter_order', 'conversation_id',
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
        if hasattr(report, 'reporter_order'):
            return report.reporter_order
        return (
            Order.objects.filter(
                product_id=report.product_id,
                buyer_id=report.reporter_id,
                status__in=[Order.Status.PAID, Order.Status.COMPLETED],
            )
            .values_list('number', flat=True)
            .first()
        )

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

    def validate(self, attrs):
        if attrs['status'] != Report.Status.UPHELD and (
            attrs.get('take_down') or attrs.get('suspend_seller')
        ):
            raise serializers.ValidationError(
                'Only an upheld report can take a listing down or suspend a seller.'
            )
        return attrs


class AdminUserSerializer(serializers.ModelSerializer):
    listing_count = serializers.IntegerField(read_only=True)
    report_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'username', 'display_name', 'email', 'is_active', 'is_staff',
            'date_joined', 'listing_count', 'report_count',
        ]


class AdminProductSerializer(serializers.ModelSerializer):
    seller = ReporterSerializer(read_only=True)
    category = serializers.CharField(source='category.name', read_only=True)
    open_reports = serializers.IntegerField(read_only=True)

    class Meta:
        model = Product
        fields = [
            'id', 'title', 'price', 'status', 'category', 'seller',
            'open_reports', 'is_deleted', 'removed_by', 'high_risk_at', 'created_at',
        ]
