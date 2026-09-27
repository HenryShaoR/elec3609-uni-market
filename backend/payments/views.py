import stripe
from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated

from orders.models import Order

stripe.api_key = settings.STRIPE_SECRET_KEY

class CreatePaymentIntentView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, number):
        try:
            order = Order.objects.get(number=number)
        except Order.DoesNotExist:
            return Response({'detail': 'Order not found.'}, status=status.HTTP_404_NOT_FOUND)

        if order.buyer_id != request.user.id:
            return Response(
                {'detail': 'Only the buyer can initiate payment.'},
                status=status.HTTP_403_FORBIDDEN,
            )
            
        if order.status != 'pending':
            return Response({'detail': 'Order is not pending.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            intent = stripe.PaymentIntent.create(
                amount=int(order.total * 100),
                currency='usd',
                metadata={'order_number': order.number},
            )
            return Response({'clientSecret': intent.client_secret})
        except Exception as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
