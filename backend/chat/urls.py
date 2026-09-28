from django.urls import path
from . import views

urlpatterns = [
    path('', views.ConversationListCreateView.as_view(), name='conversation-list'),
    path('unread-count/', views.UnreadCountView.as_view(), name='unread-count'),
    path('<int:pk>/', views.ConversationDetailView.as_view(), name='conversation-detail'),
    path('<int:pk>/messages/', views.MessageListView.as_view(), name='message-list'),
]
