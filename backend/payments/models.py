from django.db import models
from django.conf import settings

class Transaction(models.Model):
    class TransactionType(models.TextChoices):
        EARNING = 'earning', 'Earning from Sale'
        WITHDRAWAL = 'withdrawal', 'Withdrawal to Stripe'
        REFUND = 'refund', 'Refund'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='transactions')
    order = models.OneToOneField('orders.Order', on_delete=models.PROTECT, null=True, blank=True, related_name='earning')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    type = models.CharField(max_length=20, choices=TransactionType.choices)
    description = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.amount} - {self.type}"
