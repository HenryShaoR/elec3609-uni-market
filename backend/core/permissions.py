from rest_framework import permissions


class IsNotStaff(permissions.BasePermission):
    """
    Restricts access to non-staff users.
    Administrators/staff cannot participate in consumer marketplace actions.
    """
    message = 'Administrators cannot perform marketplace actions.'

    def has_permission(self, request, view):
        return not getattr(request.user, 'is_staff', False)
