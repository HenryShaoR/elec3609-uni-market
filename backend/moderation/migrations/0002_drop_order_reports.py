import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('catalog', '0004_product_deleted_at_product_is_deleted_and_more'),
        ('moderation', '0001_initial'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='report',
            name='report_targets_exactly_one_thing',
        ),
        migrations.RemoveConstraint(
            model_name='report',
            name='one_open_order_report_per_reporter',
        ),
        migrations.RemoveField(
            model_name='report',
            name='order',
        ),
        migrations.AlterField(
            model_name='report',
            name='product',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name='reports',
                to='catalog.product',
            ),
        ),
        migrations.AlterField(
            model_name='report',
            name='reason',
            field=models.CharField(
                choices=[
                    ('prohibited', 'Prohibited item'),
                    ('misleading', 'Misleading description'),
                    ('scam', 'Suspected scam'),
                    ('offensive', 'Offensive content'),
                    ('other', 'Something else'),
                ],
                max_length=12,
            ),
        ),
    ]
