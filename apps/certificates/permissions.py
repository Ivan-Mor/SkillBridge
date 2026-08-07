from rest_framework.permissions import BasePermission

from accounts.models import User


class IsOwner(BasePermission):
    """
    Доступ только владельцу объекта.
    """

    def has_object_permission(self, request, view, obj):
        return obj.user == request.user


class IsModerator(BasePermission):
    """
    Доступ только модераторам и администраторам.
    """

    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in (
            User.Role.MODERATOR,
            User.Role.ADMIN,
        )
