from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Notification
from .serializers import NotificationSerializer


class NotificationViewSet(
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    """API уведомлений текущего пользователя."""

    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()

        return Notification.objects.filter(
            recipient=self.request.user,
        ).order_by("-created_at")

    @action(
        detail=True,
        methods=["patch"],
        url_path="read",
    )
    def read(self, request, pk=None):
        """Отметить одно уведомление прочитанным."""
        notification = self.get_object()

        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read"])

        serializer = self.get_serializer(notification)
        return Response(serializer.data)

    @action(
        detail=False,
        methods=["post"],
        url_path="read-all",
    )
    def read_all(self, request):
        """Отметить все уведомления текущего пользователя прочитанными."""
        updated_count = (
            self.get_queryset()
            .filter(
                is_read=False,
            )
            .update(is_read=True)
        )

        return Response(
            {"updated_count": updated_count},
            status=status.HTTP_200_OK,
        )
