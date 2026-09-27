from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    path('intent/<str:number>/', views.CreatePaymentIntentView.as_view(), name='payment-intent'),
    path('webhook/', views.StripeWebhookView.as_view(), name='webhook'),
    path('connect/', views.StripeConnectView.as_view(), name='connect'),
    path('transactions/', views.TransactionListView.as_view(), name='transactions'),
    path('payout/', views.PayoutView.as_view(), name='payout'),
]
