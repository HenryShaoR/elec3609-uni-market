from django.db import models
from django.conf import settings

class Conversation(models.Model):
    product = models.ForeignKey('catalog.Product', on_delete=models.CASCADE, related_name='conversations')
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='buyer_conversations')
    buyer_read_count = models.IntegerField(default=0)
    seller_read_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('product', 'buyer')
        ordering = ['-updated_at']

class Message(models.Model):
    class Type(models.TextChoices):
        TEXT = 'text'
        IMAGE = 'image'
        OFFER = 'offer'

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    type = models.CharField(max_length=10, choices=Type.choices, default=Type.TEXT)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']


class Offer(models.Model):
    message = models.OneToOneField(Message, on_delete=models.CASCADE, related_name='offer')
    price = models.DecimalField(max_digits=9, decimal_places=2)
    original_price = models.DecimalField(max_digits=9, decimal_places=2)
    expires_at = models.DateTimeField()
    order = models.OneToOneField(
        'orders.Order', null=True, blank=True, on_delete=models.PROTECT,
        related_name='personalised_offer',
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gte=0), name='offer_price_nonnegative'),
            models.CheckConstraint(condition=models.Q(price__lte=models.F('original_price')), name='offer_price_within_original'),
        ]
