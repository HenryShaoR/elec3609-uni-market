from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Notification, User

from catalog.models import Product
from orders.models import Order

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


def take_listing_down(product):
    with transaction.atomic():
        held = list(
            Order.objects.select_for_update().filter(
                product=product, status=Order.Status.PENDING
            )
        )
        now = timezone.now()
        for order in held:
            order.status = Order.Status.CANCELLED
            order.closed_at = now
            order.save(update_fields=['status', 'closed_at'])
            Notification.objects.create(
                user_id=order.buyer_id,
                kind=Notification.Kind.ORDER_CANCELLED,
                title=f'Reservation {order.number} was cancelled',
                body=(
                    'UniMarket removed this listing, so your reservation has been '
                    'released and you are free to reserve something else.'
                ),
                product_id=product.id,
            )
        if held:
            product.status = Product.Status.AVAILABLE
            product.save(update_fields=['status', 'updated_at'])
        product.soft_delete()
    return len(held)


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
        seller = product.seller if product else None

        if data['take_down'] and product is None:
            return Response(
                {'detail': 'There is no listing left to take down.'},
                status=status.HTTP_409_CONFLICT,
            )
        if data['suspend_seller']:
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

        with transaction.atomic():
            if data['take_down'] and not product.is_deleted:
                take_listing_down(product)
            if data['suspend_seller']:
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


class AdminOverviewView(APIView):
    permission_classes = [IsAdministrator]

    WINDOW_DAYS = 14

    def get(self, request):
        now = timezone.now()
        week_ago = now - timedelta(days=7)
        since = (now - timedelta(days=self.WINDOW_DAYS - 1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )

        members = User.objects.aggregate(
            total=Count('id'),
            joined_this_week=Count('id', filter=Q(date_joined__gte=week_ago)),
            suspended=Count('id', filter=Q(is_active=False)),
            staff=Count('id', filter=Q(is_staff=True)),
        )
        members['selling'] = (
            Product.objects.values('seller_id').distinct().count()
        )

        listings = Product.all_objects.aggregate(
            total=Count('id', filter=Q(is_deleted=False)),
            available=Count(
                'id',
                filter=Q(is_deleted=False, status=Product.Status.AVAILABLE),
            ),
            reserved=Count(
                'id',
                filter=Q(is_deleted=False, status=Product.Status.RESERVED),
            ),
            sold=Count(
                'id', filter=Q(is_deleted=False, status=Product.Status.SOLD)
            ),
            removed=Count('id', filter=Q(is_deleted=True)),
            added_this_week=Count(
                'id', filter=Q(is_deleted=False, created_at__gte=week_ago)
            ),
        )
        listings['flagged'] = (
            Product.objects.filter(reports__status__in=Report.OPEN_STATUSES)
            .distinct()
            .count()
        )

        orders = Order.objects.aggregate(
            total=Count('id'),
            pending=Count('id', filter=Q(status=Order.Status.PENDING)),
            paid=Count('id', filter=Q(status=Order.Status.PAID)),
            cancelled=Count('id', filter=Q(status=Order.Status.CANCELLED)),
            expired=Count('id', filter=Q(status=Order.Status.EXPIRED)),
            settled_value=Sum('price', filter=Q(status=Order.Status.PAID)),
        )
        orders['settled_value'] = orders['settled_value'] or 0

        reports = Report.objects.aggregate(
            open=Count('id', filter=Q(status__in=Report.OPEN_STATUSES)),
            upheld=Count('id', filter=Q(status=Report.Status.UPHELD)),
            dismissed=Count('id', filter=Q(status=Report.Status.DISMISSED)),
            total=Count('id'),
        )

        return Response({
            'members': members,
            'listings': listings,
            'orders': orders,
            'reports': reports,
            'activity': self.activity(since),
        })

    def activity(self, since):
        buckets = {}
        sources = (
            ('joined', User.objects.filter(date_joined__gte=since), 'date_joined'),
            ('listed', Product.objects.filter(created_at__gte=since), 'created_at'),
            ('ordered', Order.objects.filter(created_at__gte=since), 'created_at'),
        )
        for key, rows, field in sources:
            counted = (
                rows.annotate(day=TruncDate(field))
                .values('day')
                .annotate(tally=Count('id'))
            )
            for row in counted:
                buckets.setdefault(row['day'], {})[key] = row['tally']

        start = timezone.localdate(since)
        days = []
        for step in range(self.WINDOW_DAYS):
            day = start + timedelta(days=step)
            found = buckets.get(day, {})
            days.append({
                'date': day.isoformat(),
                'joined': found.get('joined', 0),
                'listed': found.get('listed', 0),
                'ordered': found.get('ordered', 0),
            })
        return days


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
            Product.all_objects.select_related('seller', 'category')
            .annotate(
                open_reports=Count(
                    'reports',
                    filter=Q(reports__status__in=Report.OPEN_STATUSES),
                    distinct=True,
                )
            )
            .order_by('-created_at')
        )
        seller = self.request.query_params.get('seller', '').strip()
        if seller:
            listings = listings.filter(seller__username__iexact=seller)
        term = self.request.query_params.get('q', '').strip()
        if term:
            listings = listings.filter(
                Q(title__icontains=term) | Q(seller__username__icontains=term)
            )
        if self.request.query_params.get('flagged') == '1':
            listings = listings.filter(open_reports__gt=0)
        if self.request.query_params.get('removed') == '1':
            listings = listings.filter(is_deleted=True)
        return listings

    @action(detail=True, methods=['post'], url_path='take-down')
    def take_down(self, request, pk=None):
        product = self.get_object()
        if product.is_deleted:
            return Response(
                {'detail': 'That listing is already off the market.'},
                status=status.HTTP_409_CONFLICT,
            )
        take_listing_down(product)
        return Response(self.get_serializer(self.get_queryset().get(pk=product.pk)).data)

    @action(detail=True, methods=['post'])
    def restore(self, request, pk=None):
        product = self.get_object()
        if not product.is_deleted:
            return Response(
                {'detail': 'That listing is already on the market.'},
                status=status.HTTP_409_CONFLICT,
            )
        with transaction.atomic():
            product.is_deleted = False
            product.deleted_at = None
            if product.status == Product.Status.RESERVED and not product.orders.filter(
                status=Order.Status.PENDING
            ).exists():
                product.status = Product.Status.AVAILABLE
            product.save(
                update_fields=['is_deleted', 'deleted_at', 'status', 'updated_at']
            )
        return Response(self.get_serializer(self.get_queryset().get(pk=product.pk)).data)
