from django.conf import settings
from django.db import models
from django.utils import timezone

from catalog.models import Product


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
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['reporter', 'product'],
                condition=models.Q(status__in=['open', 'reviewing']),
                name='one_open_product_report_per_reporter',
            ),
        ]

    def __str__(self):
        return f'{self.get_reason_display()} ({self.get_status_display()})'

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    def resolve(self, status, note=''):
        self.status = status
        self.resolution_note = note
        self.resolved_at = None if status in self.OPEN_STATUSES else timezone.now()
        self.save(update_fields=['status', 'resolution_note', 'resolved_at'])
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
            models.Index(fields=['report', 'decision']),
            models.Index(fields=['user', '-created_at']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['report', 'user'],
                name='unique_peer_vote_per_user',
            )
        ]

    def __str__(self):
        return f'{self.user_id} -> {self.report_id}: {self.decision}'
