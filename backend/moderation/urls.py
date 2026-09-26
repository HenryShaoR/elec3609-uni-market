from rest_framework.routers import DefaultRouter

from . import views

app_name = 'moderation'

router = DefaultRouter()
router.register('reports', views.ReportViewSet, basename='report')

urlpatterns = router.urls
