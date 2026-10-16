from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.db.models import Count, OuterRef, Q, Subquery, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Notification, User
from core.websockets import send_badge_update

from catalog.models import Product
from orders.models import Order
from payments.models import Transaction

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



def bought_by_reporter():
    return Order.objects.filter(
        product=OuterRef('product'),
        buyer=OuterRef('reporter'),
        status__in=[Order.Status.PAID, Order.Status.COMPLETED],
    ).values('number')[:1]


def conversation_by_reporter():
    from chat.models import Conversation
    return Conversation.objects.filter(
        product=OuterRef('product'),
        buyer=OuterRef('reporter'),
    ).values('id')[:1]


def batch_suffix(product, outcome, ticket):
    if outcome == Product.TakeDown.REMOVED:
        return f'(Batch-resolved: listing was taken down via ticket #{ticket})'
    if outcome == Product.TakeDown.HIGH_RISK:
        return f'(Batch-resolved: sold listing marked high risk via ticket #{ticket})'
    if product.removed_by == Product.RemovedBy.SELLER:
        return f'(Batch-resolved via ticket #{ticket}: the seller had deleted the listing)'
    return f'(Batch-resolved: upheld via ticket #{ticket})'


def direct_note(outcome):
    if outcome == Product.TakeDown.HIGH_RISK:
        return (
            'Listing had already sold, so an administrator marked it high risk '
            'and warned the buyer.'
        )
    return 'Listing was taken down by administrator.'


def describe_outcome(product, outcome):
    if outcome == Product.TakeDown.REMOVED:
        return 'The listing was taken off the market.'
    if outcome == Product.TakeDown.HIGH_RISK:
        return (
            'The listing had already sold, so it stays visible, marked high risk, '
            'and its buyer has been warned.'
        )
    if product.removed_by == Product.RemovedBy.SELLER:
        return 'The seller had already deleted the listing.'
    return ''


def notify(user_id, title, body, product):
    Notification.objects.create(
        user_id=user_id,
        kind=Notification.Kind.TICKET_RESOLVED,
        title=title[:140],
        body=' '.join(body.split())[:300],
        product=product,
    )
    send_badge_update(user_id)


def seller_title(product, outcome):
    if outcome == Product.TakeDown.REMOVED:
        return f'Listing removed: {product.title}'
    if outcome == Product.TakeDown.HIGH_RISK:
        return f'Listing marked high risk: {product.title}'
    if product.removed_by == Product.RemovedBy.SELLER:
        return f'Deleted listing reviewed: {product.title}'
    return f'Your listing was reviewed: {product.title}'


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

        with transaction.atomic():
            product = (
                Product.all_objects.select_for_update()
                .filter(pk=data['product_id'])
                .first()
            )
            if product is None or product.is_deleted:
                return Response(
                    {'detail': 'That listing no longer exists.'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            if product.seller_id == request.user.id:
                return Response(
                    {'detail': 'You cannot report your own listing.'},
                    status=status.HTTP_409_CONFLICT,
                )

            # Ticket can only be raised if order/listing is available or paid by the reporter
            if data.get('order_id'):
                order_filter = (
                    Q(id=data['order_id'])
                    if str(data['order_id']).isdigit()
                    else Q(number=data['order_id'])
                )
                matching_order = Order.objects.filter(
                    order_filter, product=product, buyer=request.user
                ).first()
                if not matching_order:
                    return Response(
                        {'detail': 'Specified order was not found for this listing.'},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                if matching_order.status not in (Order.Status.PAID, Order.Status.COMPLETED):
                    return Response(
                        {'detail': 'A ticket can only be raised for an order that has been paid.'},
                        status=status.HTTP_403_FORBIDDEN,
                    )
            elif product.status != Product.Status.AVAILABLE:
                has_paid_order = Order.objects.filter(
                    product=product,
                    buyer=request.user,
                    status__in=[Order.Status.PAID, Order.Status.COMPLETED],
                ).exists()
                if not has_paid_order:
                    return Response(
                        {
                            'detail': (
                                'A ticket can only be raised if the listing is '
                                'available or the order has been paid by you.'
                            )
                        },
                        status=status.HTTP_403_FORBIDDEN,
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
            .prefetch_related(
                'product__images',
                'product__orders',
                'product__orders__buyer',
            )
            .annotate(
                reporter_order=Subquery(bought_by_reporter()),
                conversation_id=Subquery(conversation_by_reporter()),
            )
        )
        state = self.request.query_params.get('status', '').strip()
        if state in ('open', 'unresolved'):
            return reports.filter(status__in=Report.OPEN_STATUSES)
        if state in ('resolved', 'closed'):
            return reports.exclude(status__in=Report.OPEN_STATUSES)
        if state in dict(Report.Status.choices):
            return reports.filter(status=state)
        return reports

    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        payload = ResolveReportSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data

        with transaction.atomic():
            target = (
                Report.objects.filter(pk=pk)
                .values('id', 'product_id')
                .first()
            )
            if not target:
                return Response(
                    {'detail': 'Not found.'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            # Lock the product row first (if present) to serialize all concurrent reviews on the same listing
            product_id = target['product_id']
            if product_id:
                Product.all_objects.select_for_update().filter(pk=product_id).first()

            # Lock the target report row
            report = (
                Report.objects.select_for_update()
                .select_related('reporter', 'product', 'product__seller')
                .filter(pk=pk)
                .first()
            )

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

            outcome = Product.TakeDown.UNCHANGED
            if data['take_down']:
                outcome = product.take_down()

            if data['suspend_seller']:
                seller.is_active = False
                seller.save(update_fields=['is_active'])

            refund_amount = data.get('refund_amount')
            if refund_amount is not None:
                order = (
                    Order.objects.select_for_update()
                    .filter(
                        product=product,
                        buyer=report.reporter,
                        status__in=[Order.Status.PAID, Order.Status.COMPLETED],
                    )
                    .first()
                )
                if not order and product:
                    order = (
                        Order.objects.select_for_update()
                        .filter(
                            product=product,
                            status__in=[Order.Status.PAID, Order.Status.COMPLETED],
                        )
                        .first()
                    )
                if not order:
                    return Response(
                        {'detail': 'No paid or completed order found for this listing to refund.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                max_refund = order.total
                if refund_amount <= Decimal('0') or refund_amount > max_refund:
                    return Response(
                        {
                            'detail': (
                                f'Refund amount must be between $0.01 and ${max_refund}.'
                            )
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                R = refund_amount
                service_fee_refund = (R * Decimal('0.05')).quantize(
                    Decimal('0.01'), rounding=ROUND_HALF_UP
                )
                buyer_credit = R + service_fee_refund

                buyer = User.objects.select_for_update().get(pk=order.buyer_id)
                buyer.balance += buyer_credit
                buyer.save(update_fields=['balance'])

                Transaction.objects.create(
                    user=buyer,
                    amount=buyer_credit,
                    type=Transaction.TransactionType.REFUND,
                    description=f'Refund for order {order.number} ({product.title})',
                )

                Notification.objects.create(
                    user_id=buyer.id,
                    kind=Notification.Kind.TICKET_RESOLVED,
                    title=f'Refund processed for order {order.number}',
                    body=(
                        f'A refund of ${buyer_credit} (including service fee refund) '
                        f'has been credited to your balance for {product.title}.'
                    ),
                    product=product,
                )
                send_badge_update(buyer.id)

                if order.status == Order.Status.PAID:
                    seller_remainder = max_refund - R
                    if seller_remainder > Decimal('0'):
                        seller_user = User.objects.select_for_update().get(pk=order.seller_id)
                        seller_user.balance += seller_remainder
                        seller_user.save(update_fields=['balance'])

                        Transaction.objects.create(
                            user=seller_user,
                            amount=seller_remainder,
                            type=Transaction.TransactionType.EARNING,
                            description=f'Payout for order {order.number} ({product.title})',
                        )

                        Notification.objects.create(
                            user_id=seller_user.id,
                            kind=Notification.Kind.ORDER_PLACED,
                            title=f'Payout for order {order.number}',
                            body=(
                                f'${seller_remainder} has been added to your balance for '
                                f'{product.title}.'
                            ),
                            product=product,
                        )
                        send_badge_update(seller_user.id)

                    order.status = (
                        Order.Status.REFUNDED
                        if seller_remainder == Decimal('0')
                        else Order.Status.COMPLETED
                    )
                    order.closed_at = timezone.now()
                    order.save(update_fields=['status', 'closed_at'])
                elif order.status == Order.Status.COMPLETED and R == max_refund:
                    order.status = Order.Status.REFUNDED
                    order.save(update_fields=['status'])

                if not data.get('note'):
                    data['note'] = (
                        f'Refund of ${R} (+${service_fee_refund} fee refund) issued to buyer.'
                    )

            verdict = data['status']
            report.resolve(verdict, data.get('note', ''))
            note = report.resolution_note

            if verdict == Report.Status.REVIEWING:
                notify(
                    report.reporter_id,
                    f'Report under review: {product.title}',
                    'An administrator is looking into your report.',
                    product,
                )
                return Response(self.get_serializer(report).data)

            what = describe_outcome(product, outcome)

            others = []
            if verdict == Report.Status.UPHELD:
                batch_note = (
                    f'{note} {batch_suffix(product, outcome, report.pk)}'
                ).strip()[:500]
                others = list(
                    Report.objects.select_for_update()
                    .filter(product=product, status__in=Report.OPEN_STATUSES)
                    .exclude(pk=report.pk)
                )
                if others:
                    Report.objects.filter(
                        pk__in=[other.pk for other in others]
                    ).update(
                        status=Report.Status.UPHELD,
                        resolution_note=batch_note,
                        resolved_at=timezone.now(),
                    )

            if verdict == Report.Status.UPHELD:
                notify(
                    report.reporter_id,
                    f'Report resolved: {product.title}',
                    f'Your report has been upheld. {what} {note}',
                    product,
                )
            else:
                notify(
                    report.reporter_id,
                    f'Report resolved: {product.title}',
                    f'Your report was reviewed and no action was taken. {note}',
                    product,
                )

            for other in others:
                notify(
                    other.reporter_id,
                    f'Report resolved: {product.title}',
                    f'Your report was resolved together with ticket #{report.pk}. {what}',
                    product,
                )

            if verdict == Report.Status.UPHELD:
                seller_body = f'A report about your listing was upheld. {what} {note}'
            else:
                seller_body = (
                    'A report about your listing was reviewed and no action was taken.'
                )
            notify(seller.id, seller_title(product, outcome), seller_body, product)

        return Response(self.get_serializer(report).data)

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
            removed=Count(
                'id',
                filter=Q(is_deleted=True) & ~Q(removed_by=Product.RemovedBy.SELLER),
            ),
            deleted_by_seller=Count(
                'id',
                filter=Q(is_deleted=True, removed_by=Product.RemovedBy.SELLER),
            ),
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


def unchanged_reason(product):
    if product.removed_by == Product.RemovedBy.SELLER:
        return 'The seller already deleted this listing.'
    if product.is_deleted:
        return 'That listing is already off the market.'
    return 'This sold listing is already marked high risk.'


ADMIN_LISTING_SORTS = {
    'newest': ('-created_at',),
    'oldest': ('created_at',),
    'reported': ('-open_reports', '-created_at'),
    'price_high': ('-price', '-created_at'),
    'price_low': ('price', '-created_at'),
}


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
        )
        params = self.request.query_params

        seller = params.get('seller', '').strip()
        if seller:
            listings = listings.filter(seller__username__iexact=seller)
        term = params.get('q', '').strip()
        if term:
            listings = listings.filter(
                Q(title__icontains=term) | Q(seller__username__icontains=term)
            )
        categories = [
            slug.strip() for slug in params.get('category', '').split(',') if slug.strip()
        ]
        if categories:
            listings = listings.filter(category__slug__in=categories)
        if params.get('flagged') == '1':
            listings = listings.filter(open_reports__gt=0)

        state = params.get('status', '').strip()
        if params.get('removed') == '1' or state == 'removed':
            listings = listings.filter(is_deleted=True).exclude(
                removed_by=Product.RemovedBy.SELLER
            )
        elif state == 'deleted':
            listings = listings.filter(
                is_deleted=True, removed_by=Product.RemovedBy.SELLER
            )
        elif state == 'high_risk':
            listings = listings.filter(high_risk_at__isnull=False)
        elif state in Product.Status.values:
            listings = listings.filter(is_deleted=False, status=state)

        return listings.order_by(*ADMIN_LISTING_SORTS.get(
            params.get('sort'), ADMIN_LISTING_SORTS['newest']
        ))

    @action(detail=True, methods=['post'], url_path='take-down')
    def take_down(self, request, pk=None):
        with transaction.atomic():
            product = (
                Product.all_objects.select_for_update()
                .select_related('seller')
                .filter(pk=pk)
                .first()
            )
            if product is None:
                return Response(
                    {'detail': 'Not found.'},
                    status=status.HTTP_404_NOT_FOUND,
                )

            outcome = product.take_down()
            if outcome == Product.TakeDown.UNCHANGED:
                return Response(
                    {'detail': unchanged_reason(product)},
                    status=status.HTTP_409_CONFLICT,
                )

            what = describe_outcome(product, outcome)
            open_reports = list(
                Report.objects.select_for_update()
                .filter(product=product, status__in=Report.OPEN_STATUSES)
            )
            if open_reports:
                Report.objects.filter(
                    pk__in=[report.pk for report in open_reports]
                ).update(
                    status=Report.Status.UPHELD,
                    resolution_note=direct_note(outcome),
                    resolved_at=timezone.now(),
                )
                for report in open_reports:
                    notify(
                        report.reporter_id,
                        f'Report resolved: {product.title}',
                        f'An administrator acted on the listing you reported. {what}',
                        product,
                    )

            notify(
                product.seller_id,
                seller_title(product, outcome),
                f'An administrator reviewed your listing. {what}',
                product,
            )

        return Response(self.get_serializer(product).data)

    @action(detail=True, methods=['post'])
    def restore(self, request, pk=None):
        with transaction.atomic():
            product = (
                Product.all_objects.select_for_update()
                .select_related('seller')
                .filter(pk=pk)
                .first()
            )
            if product is None:
                return Response(
                    {'detail': 'Not found.'},
                    status=status.HTTP_404_NOT_FOUND,
                )
            if not product.is_deleted:
                return Response(
                    {'detail': 'That listing is already on the market.'},
                    status=status.HTTP_409_CONFLICT,
                )
            if product.removed_by == Product.RemovedBy.SELLER:
                return Response(
                    {
                        'detail': (
                            'The seller deleted this listing themselves, '
                            'so it cannot be restored.'
                        )
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            product.restore()
        return Response(self.get_serializer(product).data)
