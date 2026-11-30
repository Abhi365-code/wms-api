from rest_framework.permissions import BasePermission


def role_required(*roles):
    """Build a permission class that allows only the given roles."""
    class RolePermission(BasePermission):
        def has_permission(self, request, view):
            user = request.user
            return bool(user and user.is_authenticated and user.role in roles)

    return RolePermission