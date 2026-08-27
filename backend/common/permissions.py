"""Role-based permission classes.

The role ladder is ADMIN > ANALYST/OPERATOR > VIEWER. Viewers can read
everything they have access to but cannot create predictions, ingest CDMs, or
edit reports.
"""

from rest_framework import permissions

SAFE_METHODS = permissions.SAFE_METHODS


class IsAdminRole(permissions.BasePermission):
    """Only administrators (by role or Django superuser flag)."""

    message = "Administrator access is required for this endpoint."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.is_admin)


class IsNotViewerOrReadOnly(permissions.BasePermission):
    """Write access for every role except VIEWER."""

    message = "Your account has read-only access."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return user.can_write


class IsOwnerOrAdmin(permissions.BasePermission):
    """Object-level ownership check, with a read exception for shared reports."""

    message = "You do not have access to this object."

    def has_object_permission(self, request, view, obj) -> bool:
        user = request.user
        if user.is_admin:
            return True

        owner = getattr(obj, "owner", None) or getattr(obj, "created_by", None)
        if owner == user:
            return True

        # Reports explicitly marked as shared are readable by any authenticated
        # user, but still only editable by their owner.
        if request.method in SAFE_METHODS and getattr(obj, "is_shared", False):
            return True

        return False
