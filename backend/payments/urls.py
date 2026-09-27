from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    path('intent/<str:number>/', views.CreatePaymentIntentView.as_view(), name='payment-intent'),
]
