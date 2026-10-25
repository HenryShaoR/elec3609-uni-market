from django.conf import settings
from django.db import IntegrityError, models, transaction
from django.core.exceptions import ValidationError
from django.utils import timezone

from catalog.models import Product


class ReportQuerySet(models.QuerySet):
    def update(self, **kwargs):
        # Route ticket transitions through save() so order timers stay in sync.
        if {'status', 'order', 'order_id', 'product', 'product_id', 'reporter', 'reporter_id'} & kwargs.keys():
            with transaction.atomic():
                ids = list(self.order_by('product_id', 'pk').values_list('pk', flat=True))
                for pk in ids:
                    report = self.model.objects.get(pk=pk)
                    for field, value in kwargs.items():
                        if hasattr(value, 'resolve_expression'):
                            raise ValueError('Ticket transitions require literal values.')
                        setattr(report, field, value)
                    report.save(update_fields=list(kwargs))
                return len(ids)
        return super().update(**kwargs)

    def bulk_create(self, *args, **kwargs):
        raise ValueError('Create tickets with Report.save() to maintain order timers.')

    def bulk_update(self, *args, **kwargs):
        raise ValueError('Update tickets with Report.save() to maintain order timers.')

    def delete(self):
        # Retain the durable moderation history and pause evidence.
        raise ValidationError('Tickets must be resolved, not deleted.')


class Report(models.Model):
    class Reason(models.TextChoices):
        PROHIBITED = 'prohibited', 'Prohibited item'
        MISLEADING = 'misleading', 'Misleading description'
        SCAM = 'scam', 'Suspected scam'
        OFFENSIVE = 'offensive', 'Offensive content'
        OTHER = 'other', 'Something else'

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        REVIEWING = 'reviewing', 'Under review'
        UPHELD = 'upheld', 'Upheld'
        DISMISSED = 'dismissed', 'Dismissed'

    OPEN_STATUSES = (Status.OPEN, Status.REVIEWING)

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='reports'
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name='reports'
    )
    order = models.ForeignKey('orders.Order', on_delete=models.PROTECT, null=True, blank=True, related_name='tickets')
    objects = ReportQuerySet.as_manager()

    reason = models.CharField(max_length=12, choices=Reason.choices)
    detail = models.CharField(max_length=500, blank=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.OPEN
    )
    resolution_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['reporter', '-created_at']),
            models.Index(fields=['order', 'status'], name='report_order_status_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['reporter', 'product'],
                condition=models.Q(status__in=['open', 'reviewing'], order__isnull=True),
                name='one_open_listing_report_per_reporter',
            ),
        ]

    def __str__(self):
        return f'{self.get_reason_display()} ({self.get_status_display()})'

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    def clean(self):
        super().clean()
        if self.order_id:
            from orders.models import Order
            if not Order.objects.filter(pk=self.order_id, product_id=self.product_id, buyer_id=self.reporter_id).exists():
                raise ValidationError({'order': 'The ticket must concern the reporter’s own order for this product.'})

    def save(self, *args, **kwargs):
        from orders.models import Order

        if self.product_id is None:
            raise IntegrityError('A ticket requires a product.')
        with transaction.atomic():
            # Match the product-first lock order used by payment and settlement.
            Product.all_objects.select_for_update().get(pk=self.product_id)
            previous = None
            if self.pk:
                previous = Report.objects.get(pk=self.pk)
                if (previous.product_id, previous.reporter_id, previous.order_id) != (self.product_id, self.reporter_id, self.order_id):
                    raise ValidationError('Ticket product, reporter and order association cannot be changed.')
            order = (Order.objects.select_for_update().get(pk=self.order_id) if self.order_id else None)
            if previous:
                Report.objects.select_for_update().get(pk=self.pk)
            self.clean()
            if self.status not in self.Status.values:
                raise ValidationError({'status': 'Invalid ticket status.'})
            if previous is None or previous.status != self.status:
                self.resolved_at = None if self.is_open else timezone.now()
                if kwargs.get('update_fields') is not None:
                    kwargs['update_fields'] = set(kwargs['update_fields']) | {'resolved_at'}
            super().save(*args, **kwargs)
            if order:
                order.sync_completion_timer()

    def delete(self, *args, **kwargs):
        raise ValidationError('Tickets must be resolved, not deleted.')

    def resolve(self, status, note=''):
        self.status = status
        self.resolution_note = note
        self.save(update_fields=['status', 'resolution_note'])
        return self


class PeerReviewVote(models.Model):
    class Decision(models.TextChoices):
        UPHOLD = 'uphold', 'Violates Rules'
        DISMISS = 'dismiss', 'Looks Good'
        SKIP = 'skip', 'Skip'

    report = models.ForeignKey(
        Report, on_delete=models.CASCADE, related_name='peer_votes'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='peer_votes'
    )
    decision = models.CharField(max_length=10, choices=Decision.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['report', 'decision'], name='moderation__report__7677bf_idx'),
            models.Index(fields=['user', '-created_at'], name='moderation__user_id_0bc9b3_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['report', 'user'],
                name='unique_peer_vote_per_user',
            )
        ]

    def __str__(self):
        return f'{self.user_id} -> {self.report_id}: {self.decision}'
