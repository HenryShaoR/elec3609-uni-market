from rest_framework import permissions


class CanReserve(permissions.BasePermission):
    message = 'Your account is suspended, so you cannot reserve a listing.'

    def has_permission(self, request, view):
        user = request.user
        if user is None or not user.is_authenticated:
            self.message = 'Log in to reserve a listing.'
            return False
        if user.is_staff:
            self.message = 'Administrators cannot reserve or purchase listings.'
            return False
        # Suspended members retain read access to their existing orders.
        if request.method in permissions.SAFE_METHODS:
            return True
        return user.can_trade
