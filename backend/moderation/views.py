from django.db.models import Count, Q
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import User

from catalog.models import Product

from .models import Report
from .permissions import IsAdministrator
from .serializers import (
    AdminProductSerializer,
    AdminReportSerializer,
    AdminUserSerializer,
    ReportCreateSerializer,
    ReportSerializer,
    ResolveReportSerializer,
)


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


class AdminReportViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = AdminReportSerializer
    permission_classes = [IsAdministrator]
    pagination_class = None

    def get_queryset(self):
        reports = (
            Report.objects.select_related(
                'reporter', 'product', 'product__category', 'product__seller'
            )
            .prefetch_related('product__images')
        )
        state = self.request.query_params.get('status', '').strip()
        if state == 'open':
            return reports.filter(status__in=Report.OPEN_STATUSES)
        if state in dict(Report.Status.choices):
            return reports.filter(status=state)
        return reports

    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        report = self.get_object()
        payload = ResolveReportSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data

        if not report.is_open:
            return Response(
                {'detail': 'This report has already been closed.'},
                status=status.HTTP_409_CONFLICT,
            )

        product = report.product
        if data['take_down']:
            if product is None:
                return Response(
                    {'detail': 'There is no listing left to take down.'},
                    status=status.HTTP_409_CONFLICT,
                )
            product.status = Product.Status.SOLD
            product.save(update_fields=['status', 'updated_at'])

        if data['suspend_seller']:
            seller = product.seller if product else None
            if seller is None:
                return Response(
                    {'detail': 'There is no seller left to suspend.'},
                    status=status.HTTP_409_CONFLICT,
                )
            if seller.is_staff:
                return Response(
                    {'detail': 'Administrators cannot be suspended here.'},
                    status=status.HTTP_409_CONFLICT,
                )
            seller.is_active = False
            seller.save(update_fields=['is_active'])

        report.resolve(data['status'], data.get('note', ''))
        return Response(self.get_serializer(report).data)

    @action(detail=False)
    def summary(self, request):
        counts = Report.objects.aggregate(
            open=Count('id', filter=Q(status__in=Report.OPEN_STATUSES)),
            upheld=Count('id', filter=Q(status=Report.Status.UPHELD)),
            dismissed=Count('id', filter=Q(status=Report.Status.DISMISSED)),
            total=Count('id'),
        )
        counts['suspended_users'] = User.objects.filter(is_active=False).count()
        counts['listings'] = Product.objects.count()
        counts['members'] = User.objects.count()
        return Response(counts)


class AdminUserViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = AdminUserSerializer
    permission_classes = [IsAdministrator]
    pagination_class = None

    def get_queryset(self):
        people = User.objects.annotate(
            listing_count=Count('listings', distinct=True),
            report_count=Count('listings__reports', distinct=True),
        ).order_by('username')
        term = self.request.query_params.get('q', '').strip()
        if term:
            people = people.filter(
                Q(username__icontains=term) | Q(email__icontains=term)
            )
        state = self.request.query_params.get('state', '').strip()
        if state == 'suspended':
            people = people.filter(is_active=False)
        elif state == 'active':
            people = people.filter(is_active=True)
        return people

    @action(detail=True, methods=['post'])
    def suspend(self, request, pk=None):
        person = self.get_object()
        if person.is_staff:
            return Response(
                {'detail': 'Administrators cannot be suspended.'},
                status=status.HTTP_409_CONFLICT,
            )
        if person == request.user:
            return Response(
                {'detail': 'You cannot suspend yourself.'},
                status=status.HTTP_409_CONFLICT,
            )
        person.is_active = False
        person.save(update_fields=['is_active'])
        return Response(self.get_serializer(person).data)

    @action(detail=True, methods=['post'])
    def restore(self, request, pk=None):
        person = self.get_object()
        person.is_active = True
        person.save(update_fields=['is_active'])
        return Response(self.get_serializer(person).data)


class AdminProductViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = AdminProductSerializer
    permission_classes = [IsAdministrator]
    pagination_class = None

    def get_queryset(self):
        listings = (
            Product.objects.select_related('seller', 'category')
            .annotate(
                open_reports=Count(
                    'reports',
                    filter=Q(reports__status__in=Report.OPEN_STATUSES),
                    distinct=True,
                )
            )
            .order_by('-created_at')
        )
        term = self.request.query_params.get('q', '').strip()
        if term:
            listings = listings.filter(title__icontains=term)
        if self.request.query_params.get('flagged') == '1':
            listings = listings.filter(open_reports__gt=0)
        return listings

    @action(detail=True, methods=['post'], url_path='take-down')
    def take_down(self, request, pk=None):
        product = self.get_object()
        if product.status == Product.Status.SOLD:
            return Response(
                {'detail': 'That listing is already off the market.'},
                status=status.HTTP_409_CONFLICT,
            )
        product.status = Product.Status.SOLD
        product.save(update_fields=['status', 'updated_at'])
        return Response(self.get_serializer(self.get_queryset().get(pk=product.pk)).data)
