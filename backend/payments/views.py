import logging
import stripe
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, AllowAny
from decimal import Decimal

from core.permissions import IsNotStaff
from orders.models import Order, ReservationError
from catalog.models import Product

stripe.api_key = settings.STRIPE_SECRET_KEY
logger = logging.getLogger(__name__)


def get_frontend_url(request):
    """
    Dynamically resolve the frontend URL from the request's Origin header
    if it matches an allowed frontend origin; otherwise fall back to the default.
    """
    origin = request.headers.get('origin')
    if origin:
        normalized_origin = origin.rstrip('/')
        allowed = [url.rstrip('/') for url in settings.FRONTEND_URLS]
        if normalized_origin in allowed:
            return normalized_origin

    return settings.FRONTEND_URLS[0].rstrip('/') if settings.FRONTEND_URLS else 'http://localhost:5173'


class CreateCheckoutSessionView(APIView):
    permission_classes = [IsAuthenticated, IsNotStaff]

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

        if order.expires_at <= timezone.now() or order.product.is_deleted:
            return Response({'detail': 'This reservation or offer has expired or is unavailable.'}, status=status.HTTP_409_CONFLICT)

        # Check Stripe's minimum against the same cent amounts used in checkout.
        charge_cents = int(order.total * 100) + int(order.total * 100 * Decimal('0.05'))
        if 0 < charge_cents < 50:
            return Response(
                {'detail': 'Stripe requires a minimum total of A$0.50 for card payments. Ask the seller for a new offer or choose delivery if available.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            line_items = [{
                'price_data': {
                    'currency': 'aud',
                    'product_data': {
                        'name': order.product.title,
                    },
                    'unit_amount': int(order.price * 100),
                },
                'quantity': 1,
            }]
            
            if order.delivery_fee is not None:
                line_items.append({
                    'price_data': {
                        'currency': 'aud',
                        'product_data': {
                            'name': 'Delivery Fee',
                        },
                        'unit_amount': int(order.delivery_fee * 100),
                    },
                    'quantity': 1,
                })
                
            line_items.append({
                'price_data': {
                    'currency': 'aud',
                    'product_data': {
                        'name': 'Service Surcharge (5%)',
                    },
                    'unit_amount': int(order.total * 100 * Decimal('0.05')),
                },
                'quantity': 1,
            })

            frontend_url = get_frontend_url(request)
            # Redirects return to the order page; the signed webhook confirms payment.
            session_kwargs = {
                'payment_method_types': ['card'],
                'line_items': line_items,
                'mode': 'payment',
                'success_url': f"{frontend_url}/orders/{order.number}",
                'cancel_url': f"{frontend_url}/orders/{order.number}",
                'customer_email': request.user.email,
                'metadata': {'order_number': order.number},
                'payment_intent_data': {
                    'metadata': {'order_number': order.number},
                },
            }

            if order.delivery_fee is not None:
                session_kwargs['shipping_address_collection'] = {
                    'allowed_countries': ['AU'],
                }

            if order.total == 0:
                # No-cost Checkout has no PaymentIntent, but still confirms the order.
                session_kwargs.pop('payment_intent_data')
                session_kwargs['customer_creation'] = 'always'

            session = stripe.checkout.Session.create(**session_kwargs)
            return Response({'url': session.url})
        except Exception as e:
            logger.error(str(e))
            return Response({'detail': 'Unexpected error when communicating with Stripe.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@method_decorator(csrf_exempt, name='dispatch')
class StripeWebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @transaction.atomic
    def post(self, request):
        payload = request.body
        sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
        endpoint_secret = settings.STRIPE_WEBHOOK_SECRET

        # Verify the raw body before trusting checkout metadata.
        try:
            event = stripe.Webhook.construct_event(
                payload, sig_header, endpoint_secret
            )
        except ValueError:
            return HttpResponse(status=400)
        except stripe.error.SignatureVerificationError:
            return HttpResponse(status=400)

        if event.type == 'checkout.session.completed':
            session = event.data.object
            session_dict = session.to_dict()
            # Free checkout must explicitly confirm that no payment is required.
            no_cost = (session_dict.get('payment_status') == 'no_payment_required'
                       and session_dict.get('amount_total') == 0)
            if session_dict.get('payment_status') != 'paid' and not no_cost:
                return HttpResponse(status=200)
            order_number = session_dict.get('metadata', {}).get('order_number')
            payment_intent_id = session_dict.get('payment_intent')
            if not order_number:
                logger.error('Checkout webhook missing order_number: event=%s session=%s',
                             event.id, session.id)
            
            if order_number:
                try:
                    order = Order.objects.get(number=order_number)
                    # Serialize webhook retries with reservation and settlement changes.
                    Product.all_objects.select_for_update().get(pk=order.product_id)
                    order = Order.objects.select_for_update().get(pk=order.pk)
                    if no_cost and order.total != 0:
                        logger.error('No-cost checkout does not match order %s', order.number)
                        return HttpResponse(status=400)
                    if order.status == 'pending':
                        try:
                            # Save shipping address if present
                            details = session_dict.get('shipping_details') or session_dict.get('customer_details') or {}
                            if details.get('address'):
                                addr = details['address']
                                name = details.get('name') or ''
                                lines = [name, addr.get('line1'), addr.get('line2'), f"{addr.get('city')}, {addr.get('state')} {addr.get('postal_code')}", addr.get('country')]
                                order.shipping_address = '\n'.join([line for line in lines if line]).strip()
                                order.save(update_fields=['shipping_address'])
                                
                            order.mark_paid()
                        except ReservationError:
                            # A late payment cannot revive an expired or removed reservation.
                            # Refund the payment intent associated with the session
                            if payment_intent_id:
                                stripe.Refund.create(payment_intent=payment_intent_id)
                    elif order.status not in (Order.Status.PAID, Order.Status.UNDER_REVIEW, Order.Status.COMPLETED):
                        if payment_intent_id:
                            stripe.Refund.create(payment_intent=payment_intent_id)
                except Order.DoesNotExist:
                    logger.error('Checkout webhook order not found: event=%s order=%s',
                                 event.id, order_number)
                    if payment_intent_id:
                        stripe.Refund.create(payment_intent=payment_intent_id)

        return HttpResponse(status=200)

class StripeConnectView(APIView):
    permission_classes = [IsAuthenticated, IsNotStaff]

    def post(self, request):
        user = request.user
        
        if not user.stripe_account_id:
            try:
                account = stripe.Account.create(
                    type="express",
                    email=user.email,
                    business_type="individual",
                    capabilities={"transfers": {"requested": True}},
                )
                user.stripe_account_id = account.id
                user.save(update_fields=['stripe_account_id'])
            except Exception as e:
                logger.error(str(e))
                return Response({'detail': 'Unexpected error when communicating with Stripe.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Reuse the connected account but issue a fresh onboarding link each time.
        try:
            frontend_url = get_frontend_url(request)
            account_link = stripe.AccountLink.create(
                account=user.stripe_account_id,
                refresh_url=f"{frontend_url}/profile",
                return_url=f"{frontend_url}/profile",
                type="account_onboarding",
            )
            return Response({'url': account_link.url})
        except Exception as e:
            logger.error(str(e))
            return Response({'detail': 'Unexpected error when communicating with Stripe.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    def delete(self, request):
        user = request.user
        if user.stripe_account_id:
            try:
                stripe.Account.delete(user.stripe_account_id)
            except Exception:
                pass
            user.stripe_account_id = ''
            user.save(update_fields=['stripe_account_id'])
        return Response(status=status.HTTP_204_NO_CONTENT)

from .models import Transaction
from .serializers import TransactionSerializer

class TransactionListView(APIView):
    permission_classes = [IsAuthenticated, IsNotStaff]

    def get(self, request):
        transactions = Transaction.objects.filter(user=request.user)
        serializer = TransactionSerializer(transactions, many=True)
        return Response(serializer.data)

class PayoutView(APIView):
    permission_classes = [IsAuthenticated, IsNotStaff]

    def post(self, request):
        user = request.user
        if not user.stripe_account_id:
            return Response({'detail': 'No Stripe account connected.'}, status=status.HTTP_400_BAD_REQUEST)
        
        if user.balance <= 0:
            return Response({'detail': 'No balance to transfer.'}, status=status.HTTP_400_BAD_REQUEST)
            
        try:
            transfer = stripe.Transfer.create(
                amount=int(user.balance * 100),
                currency='aud',
                destination=user.stripe_account_id,
                description='Payout from UniTrade'
            )
            # Record the withdrawal only after Stripe accepts the transfer.
            Transaction.objects.create(
                user=user,
                amount=-user.balance,
                type=Transaction.TransactionType.WITHDRAWAL,
                description='Transferred to Stripe Account'
            )
            user.balance = 0
            user.save(update_fields=['balance'])
            return Response({'detail': 'Transfer successful.'})
        except Exception as e:
            logger.error(str(e))
            return Response({'detail': 'Unexpected error when communicating with Stripe.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
