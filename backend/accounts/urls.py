from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('csrf/', views.CsrfView.as_view(), name='csrf'),
    path('register/', views.RegisterView.as_view(), name='register'),
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', views.LogoutView.as_view(), name='logout'),
    path('me/', views.MeView.as_view(), name='me'),
    path('profile/', views.ProfileView.as_view(), name='profile'),
    path('notifications/', views.NotificationListView.as_view(), name='notifications'),
    path('notifications/unread-count/', views.NotificationUnreadCountView.as_view(),
         name='notifications-unread'),
    path('notifications/<int:pk>/read/', views.NotificationReadView.as_view(),
         name='notification-read'),
    path('verify-email/', views.VerifyEmailView.as_view(), name='verify-email'),
    path('password-reset/request/', views.PasswordResetRequestView.as_view(),
         name='reset-request'),
    path('password-reset/verify/', views.PasswordResetVerifyView.as_view(),
         name='reset-verify'),
    path('password-reset/confirm/', views.PasswordResetConfirmView.as_view(),
         name='reset-confirm'),
    path('resend-verification/', views.ResendVerificationView.as_view(), name='resend'),
    path('availability/', views.AvailabilityView.as_view(), name='availability'),
    path('password-policy/', views.PasswordPolicyView.as_view(), name='password-policy'),
]
