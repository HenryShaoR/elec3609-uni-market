from rest_framework.routers import DefaultRouter

from . import views

app_name = 'catalog'

router = DefaultRouter()
router.register('categories', views.CategoryViewSet, basename='category')
router.register('tags', views.TagViewSet, basename='tag')
router.register('saved', views.SavedProductViewSet, basename='saved')
router.register('', views.ProductViewSet, basename='product')

urlpatterns = router.urls
