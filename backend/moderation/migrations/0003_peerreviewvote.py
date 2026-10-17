import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('moderation', '0002_drop_order_reports'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='PeerReviewVote',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('decision', models.CharField(choices=[('uphold', 'Violates Rules'), ('dismiss', 'Looks Good'), ('skip', 'Skip')], max_length=10)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('report', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='peer_votes', to='moderation.report')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='peer_votes', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at'],
                'indexes': [
                    models.Index(fields=['report', 'decision'], name='moderation__report__7677bf_idx'),
                    models.Index(fields=['user', '-created_at'], name='moderation__user_id_0bc9b3_idx'),
                ],
                'constraints': [
                    models.UniqueConstraint(fields=['report', 'user'], name='unique_peer_vote_per_user'),
                ],
            },
        ),
    ]
