from datetime import timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Notification, User
from catalog.models import Category, Product

from .models import Order, ReservationError


def make_user(username):
    return User.objects.create_user(
        username=username, email=f'{username}@sydney.edu.au', password='Market!2026'
    )


class OrderSetup(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.buyer = make_user('buyer')
        self.category = Category.objects.get_or_create(name='Furniture')[0]
        self.product = Product.objects.create(
            seller=self.seller, category=self.category, title='Study desk',
            description='Solid pine', price=Decimal('65.00'), condition='good',
            allows_delivery=False,
        )


class OrderModelTests(OrderSetup):
    def test_placing_a_reservation_holds_the_listing(self):
        order = Order.place(self.buyer, self.product.id)
        self.product.refresh_from_db()

        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(self.product.status, Product.Status.RESERVED)
        self.assertEqual(order.price, Decimal('65.00'))
        self.assertEqual(order.seller_id, self.seller.id)

    def test_order_number_is_unique_and_prefixed(self):
        other = Product.objects.create(
            seller=self.seller, category=self.category, title='Lamp',
            description='Desk lamp', price=Decimal('12.00'), condition='good',
        )
        first = Order.place(self.buyer, self.product.id)
        second = Order.place(self.buyer, other.id)

        self.assertTrue(first.number.startswith('UM-'))
        self.assertEqual(len(first.number), 11)
        self.assertNotEqual(first.number, second.number)

    def test_expiry_window_follows_the_setting(self):
        with override_settings(ORDER_RESERVATION_TTL_MINUTES=30):
            order = Order.place(self.buyer, self.product.id)
        window = order.expires_at - order.created_at
        self.assertAlmostEqual(window.total_seconds(), 30 * 60, delta=5)

    def test_seller_cannot_reserve_their_own_listing(self):
        with self.assertRaises(ReservationError):
            Order.place(self.seller, self.product.id)

    def test_reserved_listing_cannot_be_reserved_again(self):
        Order.place(self.buyer, self.product.id)
        rival = make_user('rival')
        with self.assertRaises(ReservationError):
            Order.place(rival, self.product.id)

    def test_paying_marks_the_listing_sold(self):
        order = Order.place(self.buyer, self.product.id)
        order.mark_paid()
        self.product.refresh_from_db()

        self.assertEqual(order.status, Order.Status.PAID)
        self.assertEqual(self.product.status, Product.Status.SOLD)
        self.assertIsNotNone(order.closed_at)

    def test_cancelling_returns_the_listing_to_the_market(self):
        order = Order.place(self.buyer, self.product.id)
        order.cancel(self.buyer)
        self.product.refresh_from_db()

        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)

    def test_a_closed_order_cannot_be_paid(self):
        order = Order.place(self.buyer, self.product.id)
        order.cancel(self.buyer)
        with self.assertRaises(ReservationError):
            order.mark_paid()

    def test_expired_reservation_releases_the_listing(self):
        order = Order.place(self.buyer, self.product.id)
        Order.objects.filter(pk=order.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )

        released = Order.objects.release_expired()
        order.refresh_from_db()
        self.product.refresh_from_db()

        self.assertEqual(released, 1)
        self.assertEqual(order.status, Order.Status.EXPIRED)
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)

    def test_expiry_notifies_both_sides(self):
        order = Order.place(self.buyer, self.product.id)
        Order.objects.filter(pk=order.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        Order.objects.release_expired()

        kind = Notification.Kind.ORDER_EXPIRED
        self.assertTrue(Notification.objects.filter(user=self.buyer, kind=kind).exists())
        self.assertTrue(Notification.objects.filter(user=self.seller, kind=kind).exists())

    def test_an_expired_reservation_cannot_be_paid(self):
        order = Order.place(self.buyer, self.product.id)
        Order.objects.filter(pk=order.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        order.refresh_from_db()
        with self.assertRaises(ReservationError):
            order.mark_paid()

    def test_seller_is_notified_when_a_listing_is_reserved(self):
        order = Order.place(self.buyer, self.product.id)
        note = Notification.objects.get(
            user=self.seller, kind=Notification.Kind.ORDER_PLACED
        )
        self.assertIn(order.number, note.body)

    def test_orders_are_pickup_only_without_delivery_fee(self):
        self.product.allows_delivery = True
        self.product.delivery_fee = Decimal('8.00')
        self.product.save()

        order = Order.place(self.buyer, self.product.id, is_delivery=False)
        self.assertIsNone(order.delivery_fee)
        self.assertEqual(order.total, Decimal('65.00'))

    def test_order_place_releases_expired_reservation_from_another_buyer(self):
        order = Order.place(self.buyer, self.product.id)
        Order.objects.filter(pk=order.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        buyer2 = make_user('buyer2')
        new_order = Order.place(buyer2, self.product.id)
        self.assertEqual(new_order.buyer, buyer2)
        self.assertEqual(new_order.product_id, self.product.id)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXPIRED)


class ReservationLimitTests(OrderSetup):
    def spare(self, count):
        return [
            Product.objects.create(
                seller=self.seller, category=self.category, title=f'Spare {index}',
                description='Filler', price=Decimal('5.00'), condition='good',
            )
            for index in range(count)
        ]

    @override_settings(ORDER_MAX_OPEN_PER_USER=2)
    def test_a_buyer_cannot_hold_more_than_the_cap(self):
        extras = self.spare(2)
        Order.place(self.buyer, self.product.id)
        Order.place(self.buyer, extras[0].id)

        with self.assertRaises(ReservationError):
            Order.place(self.buyer, extras[1].id)

        self.assertEqual(
            Order.objects.filter(buyer=self.buyer, status=Order.Status.PENDING).count(), 2
        )
        extras[1].refresh_from_db()
        self.assertEqual(extras[1].status, Product.Status.AVAILABLE)

    @override_settings(ORDER_MAX_OPEN_PER_USER=1)
    def test_closing_an_order_frees_the_slot(self):
        extra = self.spare(1)[0]
        first = Order.place(self.buyer, self.product.id)
        with self.assertRaises(ReservationError):
            Order.place(self.buyer, extra.id)

        first.cancel(self.buyer)
        self.assertIsNotNone(Order.place(self.buyer, extra.id))

    @override_settings(ORDER_MAX_OPEN_PER_USER=1)
    def test_an_expired_reservation_does_not_occupy_a_slot(self):
        extra = self.spare(1)[0]
        Order.place(self.buyer, self.product.id)
        Order.objects.update(expires_at=timezone.now() - timedelta(minutes=1))

        order = Order.place(self.buyer, extra.id)
        self.assertEqual(order.status, Order.Status.PENDING)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)

    @override_settings(ORDER_MAX_OPEN_PER_USER=1)
    def test_the_cap_is_per_buyer(self):
        extra = self.spare(1)[0]
        Order.place(self.buyer, self.product.id)

        other = make_user('secondbuyer')
        self.assertIsNotNone(Order.place(other, extra.id))

    @override_settings(ORDER_MAX_OPEN_PER_USER=1)
    def test_the_api_reports_the_cap_as_a_conflict(self):
        extra = self.spare(1)[0]
        self.client.force_login(self.buyer)
        url = reverse('orders:order-list')
        self.client.post(url, {'product_id': self.product.id}, content_type='application/json')

        response = self.client.post(
            url, {'product_id': extra.id}, content_type='application/json'
        )
        self.assertEqual(response.status_code, 409)
        body = response.json()
        self.assertIn('already holding', body['detail'])
        self.assertEqual(body['reason'], 'limit_reached')

    @override_settings(ORDER_MAX_OPEN_PER_USER=2)
    def test_other_conflicts_are_not_tagged_as_the_limit(self):
        self.client.force_login(self.buyer)
        url = reverse('orders:order-list')
        self.client.post(url, {'product_id': self.product.id}, content_type='application/json')

        response = self.client.post(
            url, {'product_id': self.product.id}, content_type='application/json'
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['reason'], 'unavailable')

    def test_the_default_cap_is_two(self):
        from django.conf import settings

        self.assertEqual(settings.ORDER_MAX_OPEN_PER_USER, 2)


class OrderApiTests(OrderSetup):
    def setUp(self):
        super().setUp()
        self.list_url = reverse('orders:order-list')

    def reserve(self):
        return self.client.post(
            self.list_url, {'product_id': self.product.id}, content_type='application/json'
        )

    def test_reserving_requires_a_login(self):
        self.assertEqual(self.reserve().status_code, 403)

    def test_inactive_buyer_cannot_reserve(self):
        rookie = make_user('rookie')
        rookie.is_active = False
        rookie.save()
        self.client.force_login(rookie)
        self.assertEqual(self.reserve().status_code, 403)

    def test_buyer_can_reserve_and_receives_an_order_number(self):
        self.client.force_login(self.buyer)
        response = self.reserve()

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertTrue(body['number'].startswith('UM-'))
        self.assertEqual(body['status'], 'pending')
        self.assertEqual(body['role'], 'buyer')
        self.assertGreater(body['seconds_remaining'], 0)

    def test_reserving_a_held_listing_conflicts(self):
        self.client.force_login(self.buyer)
        self.reserve()
        self.client.force_login(make_user('rival'))
        self.assertEqual(self.reserve().status_code, 409)

    def test_buyer_and_seller_tabs_are_separated(self):
        self.client.force_login(self.buyer)
        self.reserve()

        as_buyer = self.client.get(f'{self.list_url}?role=buyer').json()
        as_seller = self.client.get(f'{self.list_url}?role=seller').json()
        self.assertEqual(len(as_buyer), 1)
        self.assertEqual(len(as_seller), 0)

        self.client.force_login(self.seller)
        incoming = self.client.get(f'{self.list_url}?role=seller').json()
        self.assertEqual(len(incoming), 1)
        self.assertEqual(incoming[0]['role'], 'seller')

    def test_strangers_cannot_read_an_order(self):
        self.client.force_login(self.buyer)
        number = self.reserve().json()['number']

        self.client.force_login(make_user('stranger'))
        url = reverse('orders:order-detail', args=[number])
        self.assertEqual(self.client.get(url).status_code, 404)


    def test_seller_can_cancel_an_incoming_reservation(self):
        self.client.force_login(self.buyer)
        number = self.reserve().json()['number']

        self.client.force_login(self.seller)
        url = reverse('orders:order-cancel', args=[number])
        response = self.client.post(url)
        self.product.refresh_from_db()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'cancelled')
        self.assertEqual(self.product.status, Product.Status.AVAILABLE)


    def test_open_count_covers_both_sides(self):
        self.client.force_login(self.buyer)
        self.reserve()

        body = self.client.get(f'{self.list_url}open-count/').json()
        self.assertEqual(body, {'buyer': 1, 'seller': 0, 'count': 1})

    def test_browsing_sweeps_expired_reservations(self):
        self.client.force_login(self.buyer)
        self.reserve()
        Order.objects.update(expires_at=timezone.now() - timedelta(minutes=1))

        listing = self.client.get(reverse('catalog:product-list')).json()
        self.product.refresh_from_db()

        self.assertEqual(self.product.status, Product.Status.AVAILABLE)
        self.assertEqual(listing['count'], 1)


class ProductDetailReservationTests(OrderSetup):
    def detail(self):
        return self.client.get(
            reverse('catalog:product-detail', args=[self.product.id])
        ).json()

    def test_guest_sees_no_reservation_of_their_own(self):
        Order.place(self.buyer, self.product.id)
        self.assertIsNone(self.detail()['my_order'])

    def test_holder_sees_their_open_reservation(self):
        order = Order.place(self.buyer, self.product.id)
        self.client.force_login(self.buyer)

        body = self.detail()['my_order']
        self.assertEqual(body['number'], order.number)
        self.assertEqual(body['status'], 'pending')
        self.assertGreater(body['seconds_remaining'], 0)

    def test_other_buyers_see_a_locked_listing(self):
        Order.place(self.buyer, self.product.id)
        self.client.force_login(make_user('onlooker'))

        body = self.detail()
        self.assertEqual(body['status'], 'reserved')
        self.assertIsNone(body['my_order'])

    def test_seller_does_not_see_a_reservation_of_their_own(self):
        Order.place(self.buyer, self.product.id)
        self.client.force_login(self.seller)
        self.assertIsNone(self.detail()['my_order'])

    def test_paying_clears_the_open_reservation(self):
        order = Order.place(self.buyer, self.product.id)
        order.mark_paid()
        self.client.force_login(self.buyer)

        body = self.detail()
        self.assertEqual(body['status'], 'sold')
        self.assertIsNone(body['my_order'])

    def test_expired_reservation_clears_on_read(self):
        Order.place(self.buyer, self.product.id)
        Order.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        self.client.force_login(self.buyer)

        body = self.detail()
        self.assertEqual(body['status'], 'available')
        self.assertIsNone(body['my_order'])


class OrderSurvivalTests(OrderSetup):
    def test_a_listing_with_orders_cannot_be_deleted(self):
        from django.db.models.deletion import ProtectedError

        Order.place(self.buyer, self.product.id)
        with self.assertRaises(ProtectedError):
            self.product.delete()

    def test_deleting_a_listing_keeps_its_order_history(self):
        order = Order.place(self.buyer, self.product.id)
        order.cancel(self.buyer)
        self.client.force_login(self.seller)

        response = self.client.delete(
            reverse('catalog:product-detail', args=[self.product.id])
        )
        self.assertEqual(response.status_code, 204)
        order.refresh_from_db()
        self.assertEqual(order.product.title, self.product.title)

    def test_the_api_reports_a_live_order_instead_of_crashing(self):
        order = Order.place(self.buyer, self.product.id)
        self.client.force_login(self.seller)

        response = self.client.delete(
            reverse('catalog:product-detail', args=[self.product.id])
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn('part-way through paying', response.json()['detail'])
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())

    def test_a_buyer_with_orders_cannot_be_deleted(self):
        from django.db.models.deletion import ProtectedError

        Order.place(self.buyer, self.product.id)
        with self.assertRaises(ProtectedError):
            self.buyer.delete()

    def test_a_listing_without_orders_still_deletes(self):
        self.client.force_login(self.seller)
        response = self.client.delete(
            reverse('catalog:product-detail', args=[self.product.id])
        )
        self.assertEqual(response.status_code, 204)

    def test_suspending_a_user_keeps_their_orders(self):
        order = Order.place(self.buyer, self.product.id)
        self.buyer.is_active = False
        self.buyer.save(update_fields=['is_active'])

        self.assertTrue(Order.objects.filter(pk=order.pk).exists())
        self.assertFalse(self.buyer.can_trade)


class StatusConflictTests(OrderSetup):
    def patch_status(self, value):
        return self.client.patch(
            reverse('catalog:product-detail', args=[self.product.id]),
            {'status': value},
            content_type='application/json',
        )

    def test_a_seller_cannot_mark_a_listing_sold_mid_order(self):
        Order.place(self.buyer, self.product.id)
        self.client.force_login(self.seller)

        response = self.patch_status('sold')
        self.product.refresh_from_db()

        self.assertEqual(response.status_code, 400)
        self.assertIn('active reservation', str(response.json()))
        self.assertEqual(self.product.status, Product.Status.RESERVED)

    def test_a_seller_cannot_release_a_listing_mid_order(self):
        Order.place(self.buyer, self.product.id)
        self.client.force_login(self.seller)

        self.assertEqual(self.patch_status('available').status_code, 400)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.RESERVED)

    def test_cancelling_the_order_frees_the_seller_to_edit_again(self):
        order = Order.place(self.buyer, self.product.id)
        order.cancel(self.buyer)
        self.client.force_login(self.seller)

        self.assertEqual(self.patch_status('sold').status_code, 200)

    def test_a_second_reservation_is_refused_cleanly_not_by_the_database(self):
        Order.place(self.buyer, self.product.id)
        Product.objects.filter(pk=self.product.pk).update(
            status=Product.Status.AVAILABLE
        )

        rival = make_user('latecomer')
        with self.assertRaises(ReservationError):
            Order.place(rival, self.product.id)

    def test_that_refusal_reaches_the_api_as_a_conflict(self):
        Order.place(self.buyer, self.product.id)
        Product.objects.filter(pk=self.product.pk).update(
            status=Product.Status.AVAILABLE
        )
        self.client.force_login(make_user('latecomer2'))

        response = self.client.post(
            reverse('orders:order-list'),
            {'product_id': self.product.id},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 409)


class ExpiredReservationHandoverTests(OrderSetup):
    def expire(self, order):
        Order.objects.filter(pk=order.pk).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )

    def test_an_expired_hold_does_not_block_the_next_buyer(self):
        first = Order.place(self.buyer, self.product.id)
        self.expire(first)

        rival = make_user('nextinline')
        second = Order.place(rival, self.product.id)

        first.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(first.status, Order.Status.EXPIRED)
        self.assertEqual(second.status, Order.Status.PENDING)
        self.assertEqual(self.product.status, Product.Status.RESERVED)

    def test_the_handover_works_through_the_api_without_a_prior_read(self):
        first = Order.place(self.buyer, self.product.id)
        self.expire(first)

        rival = make_user('nextinline2')
        self.client.force_login(rival)
        response = self.client.post(
            reverse('orders:order-list'),
            {'product_id': self.product.id},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 201)

    def test_a_live_hold_still_blocks_the_next_buyer(self):
        Order.place(self.buyer, self.product.id)
        rival = make_user('toolate')

        with self.assertRaises(ReservationError):
            Order.place(rival, self.product.id)

    def test_an_expired_hold_of_someone_else_does_not_eat_my_quota(self):
        other = make_user('quotaneighbour')
        stale = Order.place(other, self.product.id)
        self.expire(stale)

        order = Order.place(self.buyer, self.product.id)
        self.assertEqual(order.buyer, self.buyer)

    def test_both_sweeps_still_happen(self):
        spare = Product.objects.create(
            seller=self.seller, category=self.category, title='Spare',
            description='x', price=Decimal('5.00'), condition='good',
        )
        mine = Order.place(self.buyer, self.product.id)
        self.expire(mine)

        Order.place(self.buyer, spare.id)

        mine.refresh_from_db()
        self.assertEqual(mine.status, Order.Status.EXPIRED)

class OrderCompleteTests(OrderSetup):
    def setUp(self):
        super().setUp()
        self.order = Order.place(self.buyer, self.product.id)
        self.order.mark_paid()
        
        self.url = reverse('orders:order-complete', kwargs={'number': self.order.number})
        self.client.force_login(self.buyer)

    def test_complete_success(self):
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 200)
        
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.COMPLETED)
        
        self.seller.refresh_from_db()
        self.assertEqual(self.seller.balance, self.order.total)
        
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.SOLD)
        
        from payments.models import Transaction
        tx = Transaction.objects.get(user=self.seller)
        self.assertEqual(tx.amount, self.order.total)
        self.assertEqual(tx.type, 'earning')

    def test_complete_not_paid(self):
        self.order.status = Order.Status.PENDING
        self.order.save(update_fields=['status'])
        
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertIn('not paid', response.json()['detail'])

    def test_complete_not_buyer(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 409)
        self.assertIn('Only the buyer', response.json()['detail'])


class OrderRateTests(OrderSetup):
    def setUp(self):
        super().setUp()
        self.order = Order.place(self.buyer, self.product.id)
        self.order.mark_paid()
        self.order.complete(self.buyer)
        self.url = reverse('orders:order-rate', kwargs={'number': self.order.number})
        self.client.force_login(self.buyer)

    def test_buyer_can_rate_completed_order(self):
        response = self.client.post(self.url, {'score': 5, 'comment': 'Friendly and on time.'}, format='json')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIsNotNone(data['rating'])
        self.assertEqual(data['rating']['score'], 5)
        self.assertEqual(data['rating']['comment'], 'Friendly and on time.')

        from accounts.models import Rating
        rating = Rating.objects.get(order=self.order)
        self.assertEqual(rating.subject, self.seller)
        self.assertEqual(rating.rater, self.buyer)
        self.assertEqual(rating.score, 5)
        self.assertEqual(rating.comment, 'Friendly and on time.')

    def test_buyer_can_rate_refunded_order(self):
        self.order.status = Order.Status.REFUNDED
        self.order.save(update_fields=['status'])
        response = self.client.post(self.url, {'score': 3, 'comment': 'Refunded smoothly.'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['rating']['score'], 3)

    def test_buyer_can_edit_existing_rating(self):
        self.client.post(self.url, {'score': 4, 'comment': 'Initial thought.'}, format='json')
        response = self.client.post(self.url, {'score': 5, 'comment': 'Updated review!'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['rating']['score'], 5)
        self.assertEqual(response.json()['rating']['comment'], 'Updated review!')

        from accounts.models import Rating
        self.assertEqual(Rating.objects.filter(order=self.order).count(), 1)
        rating = Rating.objects.get(order=self.order)
        self.assertEqual(rating.score, 5)
        self.assertEqual(rating.comment, 'Updated review!')

    def test_cannot_rate_pending_or_paid_order(self):
        self.order.status = Order.Status.PAID
        self.order.save(update_fields=['status'])
        response = self.client.post(self.url, {'score': 5, 'comment': 'Too soon'}, format='json')
        self.assertEqual(response.status_code, 409)

    def test_seller_cannot_rate(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.url, {'score': 5, 'comment': 'Self rating'}, format='json')
        self.assertEqual(response.status_code, 403)

    def test_invalid_score_rejected(self):
        response = self.client.post(self.url, {'score': 6, 'comment': 'Too high'}, format='json')
        self.assertEqual(response.status_code, 400)

