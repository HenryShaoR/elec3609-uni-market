import tempfile
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.utils import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import Notification, Rating, User
from .models import Category, Product, ProductImage, SavedProduct, Tag


def category(name):
    return Category.objects.get_or_create(name=name)[0]


def tag(name):
    return Tag.objects.get_or_create(name=name)[0]


def make_user(username):
    user = User.objects.create_user(
        username=username, email=f'{username}@sydney.edu.au', password='Market!2026'
    )
    return user


class ProductModelTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.category = category('Textbooks')

    def build(self, **overrides):
        fields = dict(
            seller=self.seller, category=self.category, title='Book',
            description='Clean copy', price=Decimal('20.00'), condition='good',
        )
        fields.update(overrides)
        return Product.objects.create(**fields)

    def test_slug_is_derived_from_the_name(self):
        self.assertEqual(category('Desks & Chairs').slug, 'desks-chairs')
        self.assertEqual(tag('Lab Gear').slug, 'lab-gear')

    def test_new_listings_start_available_and_editable(self):
        product = self.build()

        self.assertEqual(product.status, Product.Status.AVAILABLE)
        self.assertTrue(product.is_available)
        self.assertTrue(product.is_editable)

    def test_sold_listings_are_not_editable(self):
        product = self.build(status=Product.Status.SOLD)

        self.assertFalse(product.is_editable)
        self.assertFalse(product.is_available)

    def test_database_rejects_a_listing_with_no_trade_method(self):
        with self.assertRaises(IntegrityError):
            self.build(allows_pickup=False, allows_delivery=False)

    def test_database_rejects_a_delivery_fee_without_delivery(self):
        with self.assertRaises(IntegrityError):
            self.build(allows_delivery=False, delivery_fee=Decimal('5.00'))

    def test_tags_are_many_to_many(self):
        product = self.build()
        engineering = tag('engineering')
        first_year = tag('first-year')

        product.tags.set([engineering, first_year])

        self.assertEqual(product.tags.count(), 2)
        self.assertEqual(engineering.products.count(), 1)


class ProductAccessTests(TestCase):
    def setUp(self):
        self.category = category('Textbooks')
        self.seller = make_user('seller')
        self.other = make_user('other')
        self.inactive = make_user('pending')
        self.inactive.is_active = False
        self.inactive.save()
        self.product = Product.objects.create(
            seller=self.seller, category=self.category, title='Book',
            description='Clean copy', price=Decimal('20.00'), condition='good',
        )
        self.list_url = reverse('catalog:product-list')
        self.detail_url = reverse('catalog:product-detail', args=[self.product.pk])

    def login(self, user):
        self.client.force_login(user)

    def payload(self, **overrides):
        body = {
            'title': 'Lamp', 'description': 'Works fine', 'price': '12.00',
            'condition': 'good', 'category_id': self.category.pk,
        }
        body.update(overrides)
        return body

    def test_guests_can_browse_and_read(self):
        self.assertEqual(self.client.get(self.list_url).status_code, 200)
        self.assertEqual(self.client.get(self.detail_url).status_code, 200)

    def test_guests_cannot_create(self):
        response = self.client.post(self.list_url, self.payload(), content_type='application/json')

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Product.objects.count(), 1)

    def test_inactive_users_cannot_create(self):
        self.login(self.inactive)

        response = self.client.post(self.list_url, self.payload(), content_type='application/json')

        self.assertEqual(response.status_code, 403)
        self.assertIn('Authentication credentials were not provided', response.json()['detail'])

    def test_verified_users_can_create_and_become_the_seller(self):
        self.login(self.seller)

        response = self.client.post(self.list_url, self.payload(), content_type='application/json')

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['seller']['username'], 'seller')

    def test_only_the_seller_can_edit(self):
        self.login(self.other)

        response = self.client.patch(
            self.detail_url, {'price': '1.00'}, content_type='application/json'
        )

        self.assertEqual(response.status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.price, Decimal('20.00'))

    def test_only_the_seller_can_delete(self):
        self.login(self.other)

        self.assertEqual(self.client.delete(self.detail_url).status_code, 403)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_the_seller_can_edit_and_delete(self):
        self.login(self.seller)

        patched = self.client.patch(
            self.detail_url, {'price': '18.50'}, content_type='application/json'
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(self.client.delete(self.detail_url).status_code, 204)

    def test_a_sold_listing_cannot_be_edited_or_deleted(self):
        self.product.status = Product.Status.SOLD
        self.product.save(update_fields=['status'])
        self.login(self.seller)

        patched = self.client.patch(
            self.detail_url, {'price': '5.00'}, content_type='application/json'
        )
        self.assertEqual(patched.status_code, 400)
        self.assertEqual(self.client.delete(self.detail_url).status_code, 400)

    def test_seller_cannot_change_status_to_available_while_order_is_pending(self):
        from orders.models import Order
        self.product.status = Product.Status.RESERVED
        self.product.save(update_fields=['status'])
        Order.objects.create(
            product=self.product,
            buyer=self.other,
            seller=self.seller,
            price=self.product.price,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        self.login(self.seller)

        response = self.client.patch(
            self.detail_url, {'status': 'available'}, content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('status', response.json())
        self.assertIn('active reservation', response.json()['status'][0])

    def test_is_mine_reflects_the_viewer(self):
        self.login(self.seller)
        self.assertTrue(self.client.get(self.detail_url).json()['is_mine'])

        self.client.logout()
        self.login(self.other)
        self.assertFalse(self.client.get(self.detail_url).json()['is_mine'])

    def test_trade_method_rules_are_enforced_by_the_api(self):
        self.login(self.seller)

        no_method = self.client.post(
            self.list_url,
            self.payload(allows_pickup=False, allows_delivery=False),
            content_type='application/json',
        )
        self.assertEqual(no_method.status_code, 400)
        self.assertIn('allows_pickup', no_method.json())

        stray_fee = self.client.post(
            self.list_url,
            self.payload(allows_delivery=False, delivery_fee='5.00'),
            content_type='application/json',
        )
        self.assertEqual(stray_fee.status_code, 400)
        self.assertIn('delivery_fee', stray_fee.json())


class ProductSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seller = make_user('seller')
        books = category('Textbooks')
        sports = category('Sports')
        engineering = tag('engineering')

        cls.maths = Product.objects.create(
            seller=seller, category=books, title='Engineering Mathematics',
            description='Clean copy', price=Decimal('55.00'), condition='like_new',
        )
        cls.maths.tags.add(engineering)
        cls.bike = Product.objects.create(
            seller=seller, category=sports, title='Road bike 54cm',
            description='Needs new brake pads', price=Decimal('180.00'), condition='fair',
        )
        cls.lamp = Product.objects.create(
            seller=seller, category=sports, title='Desk lamp',
            description='Works fine', price=Decimal('12.00'), condition='good',
        )
        cls.url = reverse('catalog:product-list')

    def titles(self, query=''):
        body = self.client.get(f'{self.url}?{query}').json()
        return [row['title'] for row in body['results']]

    def test_keyword_matches_title_and_description(self):
        self.assertEqual(self.titles('q=bike'), ['Road bike 54cm'])
        self.assertEqual(self.titles('q=brake'), ['Road bike 54cm'])

    def test_keyword_is_case_insensitive(self):
        self.assertEqual(self.titles('q=MATHEMATICS'), ['Engineering Mathematics'])

    def test_category_filter(self):
        self.assertEqual(self.titles('category=textbooks'), ['Engineering Mathematics'])

    def test_several_categories_can_be_combined(self):
        titles = self.titles('category=textbooks,sports')

        self.assertEqual(len(titles), 3)
        self.assertIn('Engineering Mathematics', titles)
        self.assertIn('Road bike 54cm', titles)

    def test_blank_entries_in_the_category_list_are_ignored(self):
        self.assertEqual(
            self.titles('category=textbooks,%20,'), ['Engineering Mathematics']
        )

    def test_an_empty_category_list_filters_nothing(self):
        self.assertEqual(len(self.titles('category=')), 3)

    def test_an_unknown_category_returns_nothing(self):
        self.assertEqual(self.titles('category=spaceships'), [])

    def test_condition_filter(self):
        self.assertEqual(self.titles('condition=fair'), ['Road bike 54cm'])

    def test_tag_filter(self):
        self.assertEqual(self.titles('tag=engineering'), ['Engineering Mathematics'])

    def test_price_range_filter(self):
        self.assertEqual(sorted(self.titles('min_price=20&max_price=100')),
                         ['Engineering Mathematics'])

    def test_a_malformed_price_is_ignored_rather_than_crashing(self):
        response = self.client.get(f'{self.url}?min_price=abc')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['count'], 3)

    def test_sorting_by_price(self):
        self.assertEqual(self.titles('sort=asc')[0], 'Desk lamp')
        self.assertEqual(self.titles('sort=desc')[0], 'Road bike 54cm')

    def test_no_match_returns_an_empty_page(self):
        body = self.client.get(f'{self.url}?q=xylophone').json()

        self.assertEqual(body['count'], 0)
        self.assertEqual(body['results'], [])

    def test_browse_only_returns_available_listings(self):
        self.bike.status = Product.Status.SOLD
        self.bike.save(update_fields=['status'])
        self.lamp.status = Product.Status.RESERVED
        self.lamp.save(update_fields=['status'])

        self.assertEqual(self.titles(), ['Engineering Mathematics'])

    def test_an_explicit_status_overrides_the_available_default(self):
        self.bike.status = Product.Status.SOLD
        self.bike.save(update_fields=['status'])

        self.assertEqual(self.titles('status=sold'), ['Road bike 54cm'])

    def test_results_are_paginated(self):
        body = self.client.get(self.url).json()

        self.assertIn('count', body)
        self.assertIn('next', body)
        self.assertEqual(body['count'], 3)


def make_upload(name='photo.png', fmt='PNG', content_type='image/png', size=(20, 20), pad=0):
    buffer = BytesIO()
    Image.new('RGB', size, 'white').save(buffer, format=fmt)
    payload = buffer.getvalue() + b'\0' * pad
    return SimpleUploadedFile(name, payload, content_type=content_type)


@override_settings(
    MEDIA_ROOT=tempfile.mkdtemp(),
    PRODUCT_IMAGE_MAX_BYTES=2048,
    PRODUCT_IMAGE_MAX_COUNT=3,
    PRODUCT_IMAGE_TYPES=['image/jpeg', 'image/png'],
)
class ProductImageUploadTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.other = make_user('other')
        self.product = Product.objects.create(
            seller=self.seller, category=category('Textbooks'), title='Book',
            description='Clean copy', price=Decimal('20.00'), condition='good',
        )
        self.url = reverse('catalog:product-upload-image', args=[self.product.pk])

    def upload(self, **kwargs):
        return self.client.post(self.url, {'image': make_upload(**kwargs)})

    def test_the_seller_can_upload(self):
        self.client.force_login(self.seller)

        response = self.upload()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.product.images.count(), 1)

    def test_another_user_cannot_upload(self):
        self.client.force_login(self.other)

        response = self.upload()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.product.images.count(), 0)

    def test_guests_cannot_upload(self):
        response = self.upload()

        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.product.images.count(), 0)

    def test_oversized_images_are_rejected(self):
        self.client.force_login(self.seller)

        response = self.upload(pad=4096)

        self.assertEqual(response.status_code, 400)
        self.assertIn('smaller than', response.json()['image'][0])
        self.assertEqual(self.product.images.count(), 0)

    def test_disallowed_types_are_rejected(self):
        self.client.force_login(self.seller)

        response = self.upload(name='photo.gif', fmt='GIF', content_type='image/gif')

        self.assertEqual(response.status_code, 400)
        self.assertIn('Upload one of', response.json()['image'][0])
        self.assertEqual(self.product.images.count(), 0)

    def test_a_renamed_non_image_is_rejected(self):
        self.client.force_login(self.seller)

        fake = SimpleUploadedFile('photo.png', b'not an image at all', content_type='image/png')
        response = self.client.post(self.url, {'image': fake})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.product.images.count(), 0)

    def test_the_image_count_is_capped(self):
        self.client.force_login(self.seller)
        for _ in range(3):
            self.assertEqual(self.upload().status_code, 201)

        response = self.upload()

        self.assertEqual(response.status_code, 400)
        self.assertIn('at most 3 images', response.json()['image'][0])
        self.assertEqual(self.product.images.count(), 3)

    def test_uploaded_images_appear_on_the_product(self):
        self.client.force_login(self.seller)
        self.upload()

        body = self.client.get(
            reverse('catalog:product-detail', args=[self.product.pk])
        ).json()

        self.assertEqual(len(body['images']), 1)
        self.assertTrue(ProductImage.objects.get().image.name.startswith('products/'))


class SellerSummaryTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.buyer = make_user('buyer')
        self.category = category('Textbooks')
        self.product = Product.objects.create(
            seller=self.seller, category=self.category, title='Book',
            description='Clean copy', price=Decimal('20.00'), condition='good',
        )
        self.url = reverse('catalog:product-detail', args=[self.product.pk])

    def seller_block(self):
        return self.client.get(self.url).json()['seller']

    def test_a_new_seller_has_no_sales_and_no_ratings(self):
        block = self.seller_block()

        self.assertEqual(block['sold_count'], 0)
        self.assertIsNone(block['rating_average'])
        self.assertEqual(block['rating_count'], 0)

    def test_sold_count_only_counts_sold_listings(self):
        Product.objects.create(
            seller=self.seller, category=self.category, title='Sold one',
            description='Gone', price=Decimal('5.00'), condition='good', status='sold',
        )
        Product.objects.create(
            seller=self.seller, category=self.category, title='Reserved one',
            description='Held', price=Decimal('5.00'), condition='good', status='reserved',
        )

        self.assertEqual(self.seller_block()['sold_count'], 1)

    def test_rating_average_and_count_are_exposed(self):
        Rating.objects.create(subject=self.seller, rater=self.buyer, score=4)

        block = self.seller_block()

        self.assertEqual(block['rating_average'], 4.0)
        self.assertEqual(block['rating_count'], 1)

    def test_the_list_endpoint_stays_lightweight(self):
        body = self.client.get(reverse('catalog:product-list')).json()

        self.assertNotIn('rating_average', body['results'][0]['seller'])


class SavedProductTests(TestCase):
    def setUp(self):
        self.owner = make_user('seller')
        self.buyer = make_user('buyer')
        self.other = make_user('other')
        self.category = category('Textbooks')
        self.product = Product.objects.create(
            seller=self.owner, category=self.category, title='Book',
            description='Clean copy', price=Decimal('20.00'), condition='good',
        )
        self.list_url = reverse('catalog:saved-list')

    def save_product(self, product=None):
        return self.client.post(
            self.list_url,
            {'product_id': (product or self.product).pk},
            content_type='application/json',
        )

    def test_guests_cannot_save_or_list(self):
        self.assertEqual(self.save_product().status_code, 403)
        self.assertEqual(self.client.get(self.list_url).status_code, 403)

    def test_an_authenticated_user_can_save_and_list(self):
        self.client.force_login(self.buyer)

        self.assertEqual(self.save_product().status_code, 201)

        body = self.client.get(self.list_url).json()
        self.assertEqual(len(body), 1)
        self.assertEqual(body[0]['product']['title'], 'Book')

    def test_saving_twice_is_idempotent(self):
        self.client.force_login(self.buyer)
        self.save_product()

        second = self.save_product()

        self.assertEqual(second.status_code, 200)
        self.assertEqual(SavedProduct.objects.count(), 1)

    def test_removing_a_save(self):
        self.client.force_login(self.buyer)
        self.save_product()

        response = self.client.delete(
            reverse('catalog:saved-detail', args=[self.product.pk])
        )

        self.assertEqual(response.status_code, 204)
        self.assertEqual(SavedProduct.objects.count(), 0)

    def test_a_user_only_sees_their_own_saves(self):
        self.client.force_login(self.buyer)
        self.save_product()
        self.client.logout()

        self.client.force_login(self.other)

        self.assertEqual(self.client.get(self.list_url).json(), [])

    def test_one_user_cannot_remove_another_users_save(self):
        self.client.force_login(self.buyer)
        self.save_product()
        self.client.logout()
        self.client.force_login(self.other)

        response = self.client.delete(
            reverse('catalog:saved-detail', args=[self.product.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(SavedProduct.objects.count(), 1)

    def test_bulk_remove_clears_several_at_once(self):
        second = Product.objects.create(
            seller=self.owner, category=self.category, title='Lamp',
            description='Works', price=Decimal('9.00'), condition='good',
        )
        self.client.force_login(self.buyer)
        self.save_product()
        self.save_product(second)

        response = self.client.post(
            reverse('catalog:saved-bulk-remove'),
            {'product_ids': [self.product.pk, second.pk]},
            content_type='application/json',
        )

        self.assertEqual(response.json(), {'removed': 2, 'count': 0})
        self.assertEqual(SavedProduct.objects.count(), 0)

    def test_bulk_remove_ignores_ids_that_are_not_yours(self):
        self.client.force_login(self.buyer)
        self.save_product()
        self.client.logout()
        self.client.force_login(self.other)

        response = self.client.post(
            reverse('catalog:saved-bulk-remove'),
            {'product_ids': [self.product.pk]},
            content_type='application/json',
        )

        self.assertEqual(response.json()['removed'], 0)
        self.assertEqual(SavedProduct.objects.count(), 1)

    def test_bulk_remove_rejects_an_empty_list(self):
        self.client.force_login(self.buyer)

        response = self.client.post(
            reverse('catalog:saved-bulk-remove'),
            {'product_ids': []},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)

    def test_guests_cannot_bulk_remove(self):
        response = self.client.post(
            reverse('catalog:saved-bulk-remove'),
            {'product_ids': [self.product.pk]},
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 403)

    def test_the_count_endpoint(self):
        self.client.force_login(self.buyer)
        self.save_product()

        self.assertEqual(self.client.get(reverse('catalog:saved-count')).json(), {'count': 1})

    def test_is_saved_reflects_the_viewer(self):
        detail = reverse('catalog:product-detail', args=[self.product.pk])
        self.assertFalse(self.client.get(detail).json()['is_saved'])

        self.client.force_login(self.buyer)
        self.save_product()
        self.assertTrue(self.client.get(detail).json()['is_saved'])

        self.client.logout()
        self.client.force_login(self.other)
        self.assertFalse(self.client.get(detail).json()['is_saved'])

    def test_saved_listings_stay_visible_once_sold(self):
        self.client.force_login(self.buyer)
        self.save_product()
        self.product.status = Product.Status.SOLD
        self.product.save(update_fields=['status'])

        browse = self.client.get(reverse('catalog:product-list')).json()
        self.assertEqual(browse['count'], 0)

        saved = self.client.get(self.list_url).json()
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]['product']['status'], 'sold')

    def test_saved_entries_report_the_live_status(self):
        self.client.force_login(self.buyer)
        self.save_product()

        self.product.status = Product.Status.SOLD
        self.product.save(update_fields=['status'])

        body = self.client.get(self.list_url).json()
        self.assertEqual(body[0]['product']['status'], 'sold')

    def test_deleting_a_listing_clears_it_from_saved_lists(self):
        self.client.force_login(self.buyer)
        self.save_product()

        self.product.delete()

        self.assertEqual(self.client.get(self.list_url).json(), [])


class NotificationTests(TestCase):
    def setUp(self):
        self.seller = make_user('seller')
        self.watcher = make_user('watcher')
        self.bystander = make_user('bystander')
        self.product = Product.objects.create(
            seller=self.seller, category=category('Textbooks'), title='Book',
            description='Clean copy', price=Decimal('20.00'), condition='good',
        )
        SavedProduct.objects.create(user=self.watcher, product=self.product)

    def titles(self, user):
        return list(
            Notification.objects.filter(user=user).values_list('title', flat=True)
        )

    def test_savers_hear_when_an_item_is_reserved(self):
        self.product.status = Product.Status.RESERVED
        self.product.save()

        self.assertEqual(self.titles(self.watcher), ['Book was reserved'])

    def test_savers_hear_when_an_item_is_sold(self):
        self.product.status = Product.Status.SOLD
        self.product.save()

        self.assertEqual(self.titles(self.watcher), ['Book was sold'])

    def test_people_who_did_not_save_hear_nothing(self):
        self.product.status = Product.Status.SOLD
        self.product.save()

        self.assertEqual(self.titles(self.bystander), [])

    def test_the_seller_is_not_notified_about_their_own_listing(self):
        SavedProduct.objects.create(user=self.seller, product=self.product)

        self.product.status = Product.Status.SOLD
        self.product.save()

        self.assertEqual(self.titles(self.seller), [])

    def test_going_back_to_available_notifies_nobody(self):
        self.product.status = Product.Status.SOLD
        self.product.save()
        Notification.objects.all().delete()

        self.product.status = Product.Status.AVAILABLE
        self.product.save()

        self.assertEqual(Notification.objects.count(), 0)

    def test_saving_without_a_status_change_notifies_nobody(self):
        self.product.price = Decimal('25.00')
        self.product.save()

        self.assertEqual(Notification.objects.count(), 0)

    def test_creating_a_listing_notifies_nobody(self):
        Notification.objects.all().delete()

        Product.objects.create(
            seller=self.seller, category=category('Textbooks'), title='Another',
            description='New', price=Decimal('9.00'), condition='good',
            status=Product.Status.SOLD,
        )

        self.assertEqual(Notification.objects.count(), 0)

    def test_the_api_lists_and_clears_unread(self):
        self.product.status = Product.Status.SOLD
        self.product.save()
        self.client.force_login(self.watcher)

        unread = self.client.get(reverse('accounts:notifications-unread')).json()
        self.assertEqual(unread, {'count': 1})

        rows = self.client.get(reverse('accounts:notifications')).json()
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]['is_read'])
        self.assertEqual(rows[0]['product_id'], self.product.pk)

        self.client.post(reverse('accounts:notifications'))
        self.assertEqual(
            self.client.get(reverse('accounts:notifications-unread')).json(), {'count': 0}
        )

    def test_a_user_only_sees_their_own_notifications(self):
        self.product.status = Product.Status.SOLD
        self.product.save()

        self.client.force_login(self.bystander)

        self.assertEqual(self.client.get(reverse('accounts:notifications')).json(), [])

    def test_guests_cannot_read_notifications(self):
        self.assertEqual(self.client.get(reverse('accounts:notifications')).status_code, 403)


class SellerCardTests(TestCase):
    def setUp(self):
        self.seller = make_user('carded')
        self.product = Product.objects.create(
            seller=self.seller, category=category('Books'), title='Notes',
            description='Clean', price=Decimal('9.00'), condition='good',
        )

    def test_the_detail_payload_carries_the_sellers_join_date(self):
        body = self.client.get(
            reverse('catalog:product-detail', args=[self.product.id])
        ).json()

        self.assertIn('date_joined', body['seller'])
        self.assertTrue(body['seller']['date_joined'].startswith(
            str(self.seller.date_joined.year)
        ))

    def test_the_list_payload_stays_lean(self):
        body = self.client.get(reverse('catalog:product-list')).json()
        self.assertNotIn('date_joined', body['results'][0]['seller'])


class SoftDeleteTests(TestCase):
    def setUp(self):
        self.seller = make_user('softseller')
        self.buyer = make_user('softbuyer')
        self.product = Product.objects.create(
            seller=self.seller, category=category('Books'), title='Fading',
            description='x', price=Decimal('12.00'), condition='good',
        )
        self.url = reverse('catalog:product-detail', args=[self.product.id])

    def test_deleting_keeps_the_row_and_hides_the_listing(self):
        self.client.force_login(self.seller)
        response = self.client.delete(self.url)

        self.assertEqual(response.status_code, 204)
        self.assertTrue(Product.all_objects.filter(pk=self.product.pk).exists())
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())

    def test_the_deleted_at_stamp_is_recorded(self):
        self.client.force_login(self.seller)
        self.client.delete(self.url)
        row = Product.all_objects.get(pk=self.product.pk)

        self.assertTrue(row.is_deleted)
        self.assertIsNotNone(row.deleted_at)

    def test_a_deleted_listing_is_gone_from_browse(self):
        self.client.force_login(self.seller)
        self.client.delete(self.url)

        body = self.client.get(reverse('catalog:product-list')).json()
        self.assertNotIn(
            self.product.id, [row['id'] for row in body['results']]
        )

    def test_a_deleted_listing_reads_as_a_404(self):
        self.client.force_login(self.seller)
        self.client.delete(self.url)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_a_deleted_listing_leaves_the_wishlist(self):
        SavedProduct.objects.create(user=self.buyer, product=self.product)
        self.client.force_login(self.seller)
        self.client.delete(self.url)
        self.client.force_login(self.buyer)

        rows = self.client.get(reverse('catalog:saved-list')).json()
        self.assertEqual(rows, [])
        self.assertTrue(
            SavedProduct.objects.filter(product=self.product).exists()
        )

    def test_order_history_still_reaches_the_listing(self):
        from orders.models import Order

        order = Order.place(self.buyer, self.product.id)
        order.cancel(self.buyer)
        self.client.force_login(self.seller)
        self.client.delete(self.url)

        order.refresh_from_db()
        self.assertEqual(order.product.title, 'Fading')
        self.assertTrue(order.product.is_deleted)

    def test_a_listing_with_a_live_order_cannot_be_deleted(self):
        from orders.models import Order

        Order.place(self.buyer, self.product.id)
        self.client.force_login(self.seller)

        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 409)
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_deleted)

    def test_a_past_order_no_longer_blocks_deletion(self):
        from orders.models import Order

        order = Order.place(self.buyer, self.product.id)
        order.cancel(self.buyer)
        self.client.force_login(self.seller)

        self.assertEqual(self.client.delete(self.url).status_code, 204)

    def test_a_deleted_listing_cannot_be_reserved(self):
        from orders.models import Order, ReservationError

        self.client.force_login(self.seller)
        self.client.delete(self.url)

        with self.assertRaises(ReservationError):
            Order.place(self.buyer, self.product.id)

    def test_a_stale_expired_hold_does_not_block_the_seller(self):
        from datetime import timedelta
        from django.utils import timezone
        from orders.models import Order

        Order.place(self.buyer, self.product.id)
        Order.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        self.client.force_login(self.seller)

        self.assertEqual(self.client.delete(self.url).status_code, 204)

    def test_a_deleted_listing_cannot_be_added_to_a_wishlist(self):
        self.client.force_login(self.seller)
        self.client.delete(self.url)
        self.client.force_login(self.buyer)

        response = self.client.post(
            reverse('catalog:saved-list'), {'product_id': self.product.id}
        )
        self.assertEqual(response.status_code, 400)

    def test_the_reset_command_clears_deleted_rows_too(self):
        from io import StringIO
        from django.core.management import call_command

        self.product.soft_delete()
        call_command('seed_demo', '--reset', stdout=StringIO())

        self.assertFalse(Product.all_objects.filter(pk=self.product.pk).exists())

    def test_notifications_survive_because_nothing_is_really_deleted(self):
        Notification.objects.create(
            user=self.buyer, kind=Notification.Kind.SAVED_SOLD,
            title='Fading was sold', product=self.product,
        )
        self.client.force_login(self.seller)
        self.client.delete(self.url)

        note = Notification.objects.get(user=self.buyer)
        self.assertIsNotNone(note.product)
        self.assertEqual(note.product.title, 'Fading')


class SuspendedSellerTests(TestCase):
    def setUp(self):
        self.seller = make_user('barred')
        self.shopper = make_user('passerby')
        self.product = Product.objects.create(
            seller=self.seller, category=category('Books'), title='Still listed',
            description='x', price=Decimal('30.00'), condition='good',
        )
        self.detail = reverse('catalog:product-detail', args=[self.product.id])

    def suspend(self):
        self.seller.is_active = False
        self.seller.save(update_fields=['is_active'])

    def test_their_listings_leave_the_market(self):
        self.suspend()
        body = self.client.get(reverse('catalog:product-list')).json()

        self.assertNotIn(self.product.id, [r['id'] for r in body['results']])

    def test_their_listings_cannot_be_opened(self):
        self.suspend()
        self.assertEqual(self.client.get(self.detail).status_code, 404)

    def test_nobody_can_reserve_from_them(self):
        from orders.models import Order, ReservationError

        self.suspend()
        with self.assertRaises(ReservationError):
            Order.place(self.shopper, self.product.id)

    def test_the_seller_cannot_sign_in_at_all(self):
        self.suspend()

        response = self.client.post(
            reverse('accounts:login'),
            {'identifier': 'barred', 'password': 'Market!2026'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)

    def test_a_saved_copy_drops_out_of_the_wishlist(self):
        SavedProduct.objects.create(user=self.shopper, product=self.product)
        self.suspend()
        self.client.force_login(self.shopper)

        self.assertEqual(self.client.get(reverse('catalog:saved-list')).json(), [])

    def test_restoring_the_seller_puts_everything_back(self):
        from orders.models import Order

        self.suspend()
        self.seller.is_active = True
        self.seller.save(update_fields=['is_active'])

        self.assertEqual(self.client.get(self.detail).status_code, 200)
        self.assertIsNotNone(Order.place(self.shopper, self.product.id))

    def test_an_active_seller_is_untouched(self):
        body = self.client.get(reverse('catalog:product-list')).json()
        self.assertIn(self.product.id, [r['id'] for r in body['results']])
