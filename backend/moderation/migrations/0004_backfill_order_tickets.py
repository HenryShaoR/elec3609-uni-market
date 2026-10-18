from django.db import migrations
from django.utils import timezone


def backfill(apps, schema_editor):
    Order = apps.get_model('orders', 'Order')
    Report = apps.get_model('moderation', 'Report')
    db = schema_editor.connection.alias
    observed_at = timezone.now()
    # No historical timer is created: past pauses were not recorded.
    # closed_at is the payment timestamp only for orders still in paid state.
    for order in Order.objects.using(db).filter(status='paid', closed_at__isnull=False).iterator():
        Order.objects.using(db).filter(pk=order.pk).update(paid_at=order.closed_at)
    for report in Report.objects.using(db).all().iterator():
        candidates = list(Order.objects.using(db).filter(
            product_id=report.product_id, buyer_id=report.reporter_id,
            created_at__lte=report.created_at,
            status__in=['pending', 'paid', 'completed'],
        ).values_list('pk', flat=True)[:2])
        if len(candidates) == 1:
            Report.objects.using(db).filter(pk=report.pk).update(order_id=candidates[0])
            if report.status in ('open', 'reviewing'):
                Order.objects.using(db).filter(pk=candidates[0], status__in=['paid', 'under_review']).update(
                    status='under_review', completion_paused_at=observed_at,
                )


class Migration(migrations.Migration):
    dependencies = [
        ('moderation', '0003_report_order_report_report_order_status_idx'),
        ('orders', '0005_order_completion_due_at_order_completion_paused_at_and_more'),
    ]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
