from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('orders', '0005_alter_order_status'),
        ('orders', '0005_order_completion_due_at_order_completion_paused_at_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='order',
            name='status',
            field=models.CharField(
                choices=[
                    ('pending', 'Pending payment'), ('paid', 'Paid'),
                    ('under_review', 'Under review'), ('completed', 'Completed'),
                    ('cancelled', 'Cancelled'), ('expired', 'Expired'),
                    ('refunded', 'Refunded'),
                ],
                default='pending', max_length=12,
            ),
        ),
    ]
