from django.urls import path

from . import views

app_name = 'totp'

urlpatterns = [
    path('generate/', views.GenerateTotpView.as_view(), name='generate'),
    path('verify/', views.VerifyTotpView.as_view(), name='verify'),
    path('disable/', views.DisableTotpView.as_view(), name='disable'),
]
