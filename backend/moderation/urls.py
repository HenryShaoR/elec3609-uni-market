from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

app_name = 'moderation'

router = DefaultRouter()
router.register('reports', views.ReportViewSet, basename='report')
router.register('peer-review', views.PeerReviewViewSet, basename='peer-review')
router.register('admin/reports', views.AdminReportViewSet, basename='admin-report')
router.register('admin/users', views.AdminUserViewSet, basename='admin-user')
router.register('admin/listings', views.AdminProductViewSet, basename='admin-listing')

urlpatterns = [
    path('admin/overview/', views.AdminOverviewView.as_view(), name='admin-overview'),
    *router.urls,
]
