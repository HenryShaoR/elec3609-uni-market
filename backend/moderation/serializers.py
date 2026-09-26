from rest_framework import serializers

from catalog.serializers import ProductListSerializer

from .models import Report


class ReportSerializer(serializers.ModelSerializer):
    product = ProductListSerializer(read_only=True)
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
