from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Rating, User
from catalog.models import Category, Product, Tag

RATINGS = [
    (0, 1, 5, 'Met on campus, exactly as described.'),
    (0, 2, 5, 'Quick replies and a fair price.'),
    (0, 3, 4, 'Good condition, pickup was a bit of a trek.'),
    (1, 0, 5, 'Textbook arrived spotless.'),
    (1, 2, 4, 'Happy with it overall.'),
    (1, 3, 5, 'Would buy from again.'),
    (2, 0, 4, 'Slight delay but kept me updated.'),
    (2, 1, 5, 'Very easy handover.'),
    (3, 0, 3, 'Item fine, took a while to arrange a time.'),
    (3, 2, 4, 'No complaints.'),
]

SELLERS = [
    ('seller1', 'Seller One'),
    ('mia.okafor', 'Mia Okafor'),
    ('liang.zhang', 'Liang Zhang'),
    ('arjun.patel', 'Arjun Patel'),
]

LISTINGS = [
    ('Organic Chemistry 9th ed', 'Barely used, no highlighting. Comes with the solutions booklet.', 45, 'like_new', 'textbooks', ['science', 'first-year'], 'available'),
    ('Engineering Mathematics 5th', 'Clean copy, spine intact. Covers MATH1001 and MATH1002.', 55, 'like_new', 'textbooks', ['engineering', 'first-year'], 'available'),
    ('Intro to Microeconomics', 'Some pencil notes in the margins, all erasable.', 30, 'good', 'textbooks', ['business'], 'available'),
    ('Data Structures in Java', 'Third edition, small tear on the back cover.', 25, 'fair', 'textbooks', ['engineering'], 'available'),
    ('Anatomy colouring atlas', 'Half completed, rest is blank. Great for revision.', 18, 'good', 'textbooks', ['science'], 'sold'),
    ('Mechanical keyboard', 'Brown switches, includes braided cable and keycap puller.', 70, 'like_new', 'electronics', ['design'], 'available'),
    ('Dell 24in monitor', '1080p, one HDMI and one DisplayPort. Stand included.', 95, 'good', 'electronics', [], 'available'),
    ('Wacom drawing tablet', 'Small size, pen and two spare nibs.', 60, 'good', 'electronics', ['design'], 'available'),
    ('Noise cancelling headphones', 'Battery still lasts a full day. Case has scuffs.', 110, 'fair', 'electronics', [], 'reserved'),
    ('USB-C hub, 7 ports', 'Never used, still in the box.', 22, 'new', 'electronics', ['urgent'], 'available'),
    ('Scientific calculator', 'Approved for exams. Cover included.', 20, 'good', 'electronics', ['first-year'], 'available'),
    ('Ikea desk lamp', 'Works fine, small scratch on the base.', 12, 'good', 'furniture', ['free-delivery'], 'available'),
    ('Study desk 120cm', 'Solid pine. Collection only, fits in a hatchback.', 65, 'good', 'furniture', [], 'available'),
    ('Office chair with lumbar support', 'Height adjustable, one castor squeaks.', 48, 'fair', 'furniture', [], 'available'),
    ('Bookshelf, 4 tiers', 'Flat packed again, all screws in a bag.', 35, 'good', 'furniture', ['free-delivery'], 'available'),
    ('Bedside table', 'One drawer, matches most Ikea sets.', 25, 'good', 'furniture', [], 'sold'),
    ('Kettle 1.7L', 'Boils fast, moving out sale.', 15, 'good', 'appliances', [], 'available'),
    ('Microwave 20L', 'Clean inside, turntable included.', 55, 'good', 'appliances', ['urgent'], 'available'),
    ('Rice cooker', 'Used one semester. Measuring cup included.', 28, 'like_new', 'appliances', [], 'available'),
    ('Mini fridge 50L', 'Quiet, fits under a desk. Needs defrosting once a term.', 80, 'fair', 'appliances', [], 'available'),
    ('Road bike 54cm', 'Needs new brake pads, otherwise rides well.', 180, 'fair', 'sports', ['urgent'], 'available'),
    ('Yoga mat and blocks', 'Wiped down, no tears.', 20, 'good', 'sports', [], 'available'),
    ('Tennis racquet', 'Restrung last month, grip replaced.', 40, 'good', 'sports', [], 'available'),
    ('Winter jacket size M', 'Warm, barely worn. Hood detaches.', 40, 'good', 'clothing', [], 'available'),
    ('Graduation gown, medium', 'Used once. Dry cleaned since.', 30, 'like_new', 'clothing', [], 'available'),
    ('Lab coat size S', 'Required for CHEM1001. No stains.', 15, 'good', 'clothing', ['science'], 'available'),
    ('Desk plant with pot', 'Low maintenance pothos, hard to kill.', 10, 'good', 'other', [], 'available'),
    ('Whiteboard 60x90cm', 'Comes with four markers and an eraser.', 24, 'good', 'other', ['free-delivery'], 'available'),
]


class Command(BaseCommand):
    help = 'Create demo sellers and product listings for local development.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Delete every existing product before seeding.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options['reset']:
            removed = Product.all_objects.all().delete()[0]
            self.stdout.write(f'Removed {removed} existing rows.')

        sellers = []
        for username, display_name in SELLERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    'email': f'{username}@sydney.edu.au',
                    'display_name': display_name,
                },
            )
            if created:
                user.set_password('Market!2026')
                user.save(update_fields=['password'])
            sellers.append(user)

        admin_user, admin_created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@sydney.edu.au',
                'display_name': 'Administrator',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if admin_created:
            admin_user.set_password('Market!2026')
            admin_user.save(update_fields=['password'])
        elif not admin_user.is_staff or not admin_user.is_superuser:
            admin_user.is_staff = True
            admin_user.is_superuser = True
            admin_user.save(update_fields=['is_staff', 'is_superuser'])

        categories = {category.slug: category for category in Category.objects.all()}
        tags = {tag.slug: tag for tag in Tag.objects.all()}

        made = 0
        for index, row in enumerate(LISTINGS):
            title, description, price, condition, category, tag_slugs, status = row
            product, created = Product.objects.get_or_create(
                title=title,
                defaults={
                    'seller': sellers[index % len(sellers)],
                    'category': categories[category],
                    'description': description,
                    'price': Decimal(price),
                    'condition': condition,
                    'status': status,
                    'allows_pickup': True,
                    'allows_delivery': 'free-delivery' in tag_slugs,
                    'delivery_fee': Decimal(0) if 'free-delivery' in tag_slugs else None,
                },
            )
            if created:
                product.tags.set([tags[slug] for slug in tag_slugs if slug in tags])
                made += 1

        rated = 0
        for subject_index, rater_index, score, comment in RATINGS:
            _entry, created = Rating.objects.get_or_create(
                subject=sellers[subject_index],
                rater=sellers[rater_index],
                defaults={'score': score, 'comment': comment},
            )
            if created:
                rated += 1

        self.stdout.write(f'{rated} ratings created.')
        self.stdout.write(self.style.SUCCESS(
            f'{made} listings created, {Product.objects.count()} in total '
            f'across {len(sellers)} sellers.'
        ))
