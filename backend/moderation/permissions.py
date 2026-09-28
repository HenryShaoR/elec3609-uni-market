from rest_framework import permissions


class IsAdministrator(permissions.IsAdminUser):
    message = 'This area is for administrators.'
