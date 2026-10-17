from rest_framework import permissions


class IsSellerOrReadOnly(permissions.BasePermission):
    message = 'You can only change your own listings.'

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.seller_id == getattr(request.user, 'id', None)


class CanListProducts(permissions.BasePermission):
    message = 'Your account is suspended, so you cannot list a product.'

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        user = request.user
        if user is None or not user.is_authenticated:
            self.message = 'Log in to list a product.'
            return False
        if user.is_staff:
            self.message = 'Administrators cannot list products.'
            return False
        return user.can_trade
