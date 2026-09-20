from django.db import migrations

CATEGORIES = [
    ('Textbooks', 1),
    ('Electronics', 2),
    ('Furniture', 3),
    ('Clothing', 4),
    ('Appliances', 5),
    ('Sports', 6),
    ('Other', 7),
]

TAGS = [
    'engineering', 'science', 'business', 'design',
    'first-year', 'postgraduate', 'free-delivery', 'urgent',
]


def seed(apps, schema_editor):
    Category = apps.get_model('catalog', 'Category')
    Tag = apps.get_model('catalog', 'Tag')
    for name, position in CATEGORIES:
        Category.objects.get_or_create(
            name=name,
            defaults={'slug': name.lower().replace(' ', '-'), 'position': position},
        )
    for name in TAGS:
        Tag.objects.get_or_create(name=name, defaults={'slug': name})


def unseed(apps, schema_editor):
    apps.get_model('catalog', 'Category').objects.filter(
        name__in=[c for c, _ in CATEGORIES]
    ).delete()
    apps.get_model('catalog', 'Tag').objects.filter(name__in=TAGS).delete()


class Migration(migrations.Migration):
    dependencies = [('catalog', '0001_initial')]
    operations = [migrations.RunPython(seed, unseed)]
