from django.urls import path

from . import views

app_name = 'totp'

urlpatterns = [
    path('generate/', views.GenerateTotpView.as_view(), name='generate'),
    path('regenerate/', views.GenerateTotpView.as_view(), name='regenerate'),
    path('verify/', views.VerifyTotpView.as_view(), name='verify'),
    path('verify-2fa/', views.VerifyTotpView.as_view(), name='verify-2fa'),
    path('status/', views.TotpStatusView.as_view(), name='status'),
    path('disable/', views.DisableTotpView.as_view(), name='disable'),
]
