from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync


def send_order_update(order_number, *user_ids):
    channel_layer = get_channel_layer()
    if channel_layer:
        for user_id in set(user_ids):
            if user_id:
                async_to_sync(channel_layer.group_send)(
                    f'user_{user_id}',
                    {'type': 'order_updated', 'order_number': order_number},
                )


def send_badge_update(*user_ids):
    # Clients refetch badge counts; the event carries no potentially stale totals.
    channel_layer = get_channel_layer()
    if not channel_layer:
        return
    for user_id in set(user_ids):
        if user_id:
            async_to_sync(channel_layer.group_send)(
                f'user_{user_id}',
                {
                    'type': 'badge_update',
                }
            )
