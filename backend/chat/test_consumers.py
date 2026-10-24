from contextlib import asynccontextmanager

from django.test import TransactionTestCase, override_settings
from asgiref.sync import sync_to_async
from channels.db import database_sync_to_async
from channels.layers import get_channel_layer
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from decimal import Decimal

from accounts.models import User
from catalog.models import Category, Product
from .models import Conversation, Message
from .consumers import NotificationConsumer
from .routing import websocket_urlpatterns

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
        self.assertEqual(await Message.objects.acount(), 0)

    @asynccontextmanager
    async def connected_clients(self, *users):
        """Exercise the real notification route and always close test sockets."""
        clients = []
        try:
            for user in users:
                client = WebsocketCommunicator(
                    URLRouter(websocket_urlpatterns), '/ws/notifications/'
                )
                client.scope['user'] = user
                clients.append(client)
                connected, _ = await client.connect()
                self.assertTrue(connected)
            yield clients
        finally:
            for client in clients:
                await client.disconnect()

    @database_sync_to_async
    def seed_unread_messages(self, reader):
        sender = self.seller if reader == self.buyer else self.buyer
        Message.objects.bulk_create([
            Message(conversation=self.conversation, sender=sender, text='Is this available?'),
            Message(conversation=self.conversation, sender=sender, text='Can we meet today?'),
        ])
        if reader == self.buyer:
            self.conversation.seller_read_count = 2
        else:
            self.conversation.buyer_read_count = 2
        self.conversation.save()

    async def assert_read_counts(self, buyer_count, seller_count):
        await self.conversation.arefresh_from_db()
        self.assertEqual(self.conversation.buyer_read_count, buyer_count)
        self.assertEqual(self.conversation.seller_read_count, seller_count)

    async def test_seller_reply_is_saved_and_delivered_only_to_participants(self):
        await self.seed_unread_messages(self.seller)
        async with self.connected_clients(self.buyer, self.seller, self.other_user) as clients:
            buyer, seller, outsider = clients
            await seller.send_json_to({
                'conversation_id': self.conversation.pk,
                'message': 'Yes, meet at the library.',
            })
            response = await buyer.receive_json_from()
            self.assertEqual(await seller.receive_json_from(), response)
            self.assertEqual(response['type'], 'chat_message')
            self.assertEqual(response['conversation_id'], self.conversation.pk)
            message = response['message']
            self.assertEqual(message['sender'], self.seller.pk)
            self.assertEqual(message['type'], Message.Type.TEXT)
            self.assertEqual(message['text'], 'Yes, meet at the library.')
            saved = await Message.objects.aget(pk=message['id'])
            self.assertEqual(saved.conversation_id, self.conversation.pk)
            self.assertEqual(saved.sender_id, self.seller.pk)
            self.assertEqual(saved.text, message['text'])
            self.assertEqual(await Message.objects.acount(), 3)
            await self.assert_read_counts(2, 3)
            self.assertTrue(await outsider.receive_nothing())

    async def test_buyer_marks_all_messages_read_and_repeat_does_not_increment_count(self):
        await self.seed_unread_messages(self.buyer)
        async with self.connected_clients(self.buyer, self.seller, self.other_user) as clients:
            buyer, seller, outsider = clients
            for _ in range(2):
                await buyer.send_json_to({
                    'type': 'mark_read', 'conversation_id': self.conversation.pk,
                })
                self.assertEqual(await seller.receive_json_from(), {
                    'type': 'chat_read_receipt',
                    'conversation_id': self.conversation.pk,
                    'read_count': 2,
                })
                await self.assert_read_counts(2, 2)
            self.assertEqual(await Message.objects.acount(), 2)
            self.assertTrue(await buyer.receive_nothing())
            self.assertTrue(await outsider.receive_nothing())

    async def test_seller_marks_read_without_changing_buyer_read_count(self):
        await self.seed_unread_messages(self.seller)
        # One buyer message is still unread by its sender on another device.
        await Conversation.objects.filter(pk=self.conversation.pk).aupdate(buyer_read_count=1)
        async with self.connected_clients(self.buyer, self.seller) as (buyer, seller):
            await seller.send_json_to({
                'type': 'mark_read', 'conversation_id': self.conversation.pk,
            })
            self.assertEqual(await buyer.receive_json_from(), {
                'type': 'chat_read_receipt',
                'conversation_id': self.conversation.pk,
                'read_count': 2,
            })
            await self.assert_read_counts(1, 2)
            self.assertTrue(await seller.receive_nothing())

    async def test_marking_empty_conversation_read_sends_zero_receipt(self):
        async with self.connected_clients(self.buyer, self.seller) as (buyer, seller):
            await buyer.send_json_to({
                'type': 'mark_read', 'conversation_id': self.conversation.pk,
            })
            self.assertEqual(await seller.receive_json_from(), {
                'type': 'chat_read_receipt',
                'conversation_id': self.conversation.pk,
                'read_count': 0,
            })
            await self.assert_read_counts(0, 0)
            self.assertEqual(await Message.objects.acount(), 0)

    async def test_outsider_cannot_mark_other_peoples_messages_read(self):
        await self.seed_unread_messages(self.buyer)
        async with self.connected_clients(self.buyer, self.seller, self.other_user) as clients:
            buyer, seller, outsider = clients
            await outsider.send_json_to({
                'type': 'mark_read', 'conversation_id': self.conversation.pk,
            })
            for client in clients:
                self.assertTrue(await client.receive_nothing())
            await self.assert_read_counts(0, 2)
            self.assertEqual(await Message.objects.acount(), 2)

    async def test_incomplete_or_nonexistent_message_target_has_no_side_effects(self):
        missing_id = self.conversation.pk + 1000
        payloads = [
            {},
            {'message': 'Missing conversation'},
            {'conversation_id': self.conversation.pk},
            {'conversation_id': self.conversation.pk, 'message': ''},
            {'conversation_id': missing_id, 'message': 'No such conversation'},
        ]
        async with self.connected_clients(self.buyer, self.seller) as clients:
            buyer, seller = clients
            for payload in payloads:
                with self.subTest(payload=payload):
                    await buyer.send_json_to(payload)
                    self.assertTrue(await buyer.receive_nothing())
                    self.assertTrue(await seller.receive_nothing())
                    self.assertEqual(await Message.objects.acount(), 0)
                    await self.assert_read_counts(0, 0)

    async def test_missing_or_nonexistent_read_target_has_no_side_effects(self):
        await self.seed_unread_messages(self.buyer)
        async with self.connected_clients(self.buyer, self.seller) as clients:
            buyer, seller = clients
            for conversation_id in (None, self.conversation.pk + 1000):
                with self.subTest(conversation_id=conversation_id):
                    await buyer.send_json_to({
                        'type': 'mark_read', 'conversation_id': conversation_id,
                    })
                    self.assertTrue(await buyer.receive_nothing())
                    self.assertTrue(await seller.receive_nothing())
                    await self.assert_read_counts(0, 2)
                    self.assertEqual(await Message.objects.acount(), 2)

    async def test_badge_update_reaches_all_sessions_of_the_target_user(self):
        async with self.connected_clients(self.buyer, self.buyer, self.other_user) as clients:
            await get_channel_layer().group_send(
                f'user_{self.buyer.pk}', {'type': 'badge_update'}
            )
            for client in clients[:2]:
                self.assertEqual(await client.receive_json_from(), {'type': 'badge_update'})
            self.assertTrue(await clients[2].receive_nothing())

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
