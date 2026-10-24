from django.test import TransactionTestCase, override_settings
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from decimal import Decimal

from accounts.models import User
from catalog.models import Category, Product
from .models import Conversation
from .consumers import NotificationConsumer

def make_user(username):
    user = User.objects.create_user(
        username=username, email=f'{username}@sydney.edu.au', password='Market!2026'
    )
    return user

def category(name):
    return Category.objects.get_or_create(name=name)[0]

@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}})
class NotificationConsumerTests(TransactionTestCase):
    def setUp(self):
        self.seller = make_user('ws_seller')
        self.buyer = make_user('ws_buyer')
        self.other_user = make_user('ws_other')
        self.cat = category('WS_Cat')
        self.product = Product.objects.create(
            seller=self.seller, 
            category=self.cat, 
            title='WS Book',
            description='clean', 
            price=Decimal('20.00'), 
            condition='good',
            allows_pickup=True, 
            allows_delivery=False, 
            status='available'
        )
        self.conversation = Conversation.objects.create(
            product=self.product,
            buyer=self.buyer
        )

    async def test_unauthenticated_connection_rejected(self):
        from django.contrib.auth.models import AnonymousUser
        communicator = WebsocketCommunicator(NotificationConsumer.as_asgi(), "/ws/notifications/")
        communicator.scope['user'] = AnonymousUser()
        connected, _ = await communicator.connect()
        self.assertFalse(connected)

    async def test_authenticated_connection_accepted(self):
        communicator = WebsocketCommunicator(NotificationConsumer.as_asgi(), "/ws/notifications/")
        communicator.scope['user'] = self.buyer
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        await communicator.disconnect()

    async def test_order_updates_reach_only_buyer_and_seller(self):
        from core.websockets import send_order_update
        clients = []
        for user in (self.buyer, self.seller, self.other_user):
            client = WebsocketCommunicator(NotificationConsumer.as_asgi(), '/ws/notifications/')
            client.scope['user'] = user
            connected, _ = await client.connect()
            self.assertTrue(connected)
            clients.append(client)
        await sync_to_async(send_order_update)('UM-LIVEORDER', self.buyer.pk, self.seller.pk)
        for client in clients[:2]:
            self.assertEqual(await client.receive_json_from(), {
                'type': 'order_updated', 'order_number': 'UM-LIVEORDER',
            })
        self.assertTrue(await clients[2].receive_nothing())
        for client in clients:
            await client.disconnect()

    async def test_receive_and_broadcast_message(self):
        # Buyer connects
        buyer_comm = WebsocketCommunicator(NotificationConsumer.as_asgi(), "/ws/notifications/")
        buyer_comm.scope['user'] = self.buyer
        connected, _ = await buyer_comm.connect()
        self.assertTrue(connected)

        # Seller connects
        seller_comm = WebsocketCommunicator(NotificationConsumer.as_asgi(), "/ws/notifications/")
        seller_comm.scope['user'] = self.seller
        connected, _ = await seller_comm.connect()
        self.assertTrue(connected)

        # Buyer sends message
        payload = {
            "message": "Hello from buyer",
            "conversation_id": self.conversation.id
        }
        await buyer_comm.send_json_to(payload)

        # Seller receives message
        response = await seller_comm.receive_json_from()
        self.assertEqual(response['type'], 'chat_message')
        self.assertEqual(response['conversation_id'], self.conversation.id)
        self.assertEqual(response['message']['text'], "Hello from buyer")
        self.assertEqual(response['message']['sender'], self.buyer.id)

        # Buyer also receives echo back
        buyer_resp = await buyer_comm.receive_json_from()
        self.assertEqual(buyer_resp['message']['text'], "Hello from buyer")

        await buyer_comm.disconnect()
        await seller_comm.disconnect()

    async def test_cannot_send_message_to_unauthorized_conversation(self):
        comm = WebsocketCommunicator(NotificationConsumer.as_asgi(), "/ws/notifications/")
        comm.scope['user'] = self.other_user
        connected, _ = await comm.connect()
        self.assertTrue(connected)

        # Other user tries to send to a conversation they are not in
        payload = {
            "message": "Hacker msg",
            "conversation_id": self.conversation.id
        }
        await comm.send_json_to(payload)

        # Should not echo back or save
        self.assertTrue(await comm.receive_nothing())
        await comm.disconnect()

    async def test_seller_offer_is_persisted_and_broadcast_only_to_participants(self):
        clients = []
        for user in (self.seller, self.buyer, self.other_user):
            client = WebsocketCommunicator(NotificationConsumer.as_asgi(), '/ws/notifications/')
            client.scope['user'] = user
            await client.connect()
            clients.append(client)
        await clients[0].send_json_to({
            'type': 'create_offer', 'conversation_id': self.conversation.pk, 'price': '12.50',
        })
        seller_event = await clients[0].receive_json_from()
        buyer_event = await clients[1].receive_json_from()
        self.assertEqual(seller_event, buyer_event)
        self.assertEqual(buyer_event['type'], 'chat_message')
        self.assertEqual(buyer_event['message']['offer']['price'], '12.50')
        self.assertEqual(buyer_event['message']['offer']['status'], 'active')
        self.assertTrue(await clients[2].receive_nothing())
        from .models import Offer
        self.assertEqual(await sync_to_async(Offer.objects.count)(), 1)
        for client in clients:
            await client.disconnect()

    async def test_invalid_offers_report_errors_without_disconnect_or_persistence(self):
        client = WebsocketCommunicator(NotificationConsumer.as_asgi(), '/ws/notifications/')
        client.scope['user'] = self.buyer
        await client.connect()
        await client.send_json_to({'type': 'create_offer', 'conversation_id': self.conversation.pk, 'price': '10'})
        self.assertEqual((await client.receive_json_from())['type'], 'offer_error')
        await client.send_json_to({'message_type': 'offer', 'message': 'Forged offer', 'conversation_id': self.conversation.pk})
        self.assertTrue(await client.receive_nothing())
        await client.send_json_to({'message': 'Still connected', 'conversation_id': self.conversation.pk})
        self.assertEqual((await client.receive_json_from())['message']['text'], 'Still connected')
        await client.disconnect()

    async def test_open_socket_rechecks_seller_permissions_before_creating_offer(self):
        from .models import Offer

        client = WebsocketCommunicator(NotificationConsumer.as_asgi(), '/ws/notifications/')
        client.scope['user'] = self.seller
        await client.connect()
        try:
            for flags in ({'is_active': False}, {'is_active': True, 'is_staff': True}):
                await sync_to_async(User.objects.filter(pk=self.seller.pk).update)(**flags)
                await client.send_json_to({
                    'type': 'create_offer', 'conversation_id': self.conversation.pk, 'price': '10.00',
                })
                self.assertEqual((await client.receive_json_from())['type'], 'offer_error')
                self.assertEqual(await sync_to_async(Offer.objects.count)(), 0)
        finally:
            await client.disconnect()
