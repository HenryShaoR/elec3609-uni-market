from django.urls import path
from . import views

app_name = 'storage'

urlpatterns = [
    path('presigned-url/', views.presigned_url, name='presigned-url'),
    path('delete/', views.delete_file, name='delete-file'),
]
