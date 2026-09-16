from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('register/', views.RegisterView.as_view(), name='register'),
    path('verify-email/', views.VerifyEmailView.as_view(), name='verify-email'),
    path('resend-verification/', views.ResendVerificationView.as_view(), name='resend'),
    path('availability/', views.AvailabilityView.as_view(), name='availability'),
    path('password-policy/', views.PasswordPolicyView.as_view(), name='password-policy'),
]
