from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync

def send_badge_update(*user_ids):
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
