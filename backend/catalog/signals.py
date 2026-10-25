from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from accounts.models import Notification
from core.websockets import send_badge_update

from .models import Product, SavedProduct

LEAVING_AVAILABLE = {
    Product.Status.RESERVED: (
        Notification.Kind.SAVED_RESERVED,
        'reserved',
        'Someone has put a deposit on it, so it cannot be bought right now.',
    ),
    Product.Status.SOLD: (
        Notification.Kind.SAVED_SOLD,
        'sold',
        'It has been sold, so it is no longer available.',
    ),
}


@receiver(pre_save, sender=Product)
def remember_previous_status(sender, instance, **kwargs):
    # Preserve the stored status for the notification check after saving.
    if not instance.pk:
        instance._previous_status = None
        return
    instance._previous_status = (
        Product.objects.filter(pk=instance.pk).values_list('status', flat=True).first()
    )


@receiver(post_save, sender=Product)
def notify_savers_on_status_change(sender, instance, created, **kwargs):
    if created:
        return

    previous = getattr(instance, '_previous_status', None)
    if previous is None or previous == instance.status:
        return

    change = LEAVING_AVAILABLE.get(instance.status)
    if change is None:
        return

    kind, verb, body = change
    watchers = (
        SavedProduct.objects.filter(product=instance)
        .exclude(user_id=instance.seller_id)
        .values_list('user_id', flat=True)
    )
    Notification.objects.bulk_create([
        Notification(
            user_id=user_id,
            kind=kind,
            title=f'{instance.title} was {verb}',
            body=body,
            product=instance,
        )
        for user_id in watchers
    ])
    send_badge_update(*watchers)
