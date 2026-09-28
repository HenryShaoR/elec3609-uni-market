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

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    type = models.CharField(max_length=10, choices=Type.choices, default=Type.TEXT)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
