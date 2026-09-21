from rest_framework.routers import DefaultRouter

from . import views

app_name = 'catalog'

router = DefaultRouter()
router.register('products', views.ProductViewSet, basename='product')
router.register('categories', views.CategoryViewSet, basename='category')
router.register('tags', views.TagViewSet, basename='tag')
router.register('saved', views.SavedProductViewSet, basename='saved')

urlpatterns = router.urls
