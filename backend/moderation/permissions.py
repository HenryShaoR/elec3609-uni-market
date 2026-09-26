from rest_framework import permissions


class IsAdministrator(permissions.BasePermission):
    message = 'This area is for administrators.'

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff)
