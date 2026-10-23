from django.db.models import Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import SessionLog
from .serializers import ChatMessageSerializer, SessionLogSerializer
from .services import accept_session, cancel_session, confirm_session, end_session


class SessionLogViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    """Сессии: offer + accept/end/confirm/cancel + история чата. Чужие → 404."""

    serializer_class = SessionLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Генерация OpenAPI-схемы идёт с AnonymousUser — отдаём пустой qs.
        if getattr(self, "swagger_fake_view", False):
            return SessionLog.objects.none()

        user = self.request.user
        return SessionLog.objects.filter(
            Q(mentor=user) | Q(student=user)
        ).select_related("mentor", "student", "skill", "offered_by")

    def _act(self, request, handler):
        session = handler(self.get_object(), request.user)
        return Response(self.get_serializer(session).data)

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        return self._act(request, accept_session)

    @action(detail=True, methods=["post"])
    def end(self, request, pk=None):
        return self._act(request, end_session)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        return self._act(request, confirm_session)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._act(request, cancel_session)

    @action(detail=True, methods=["get"], serializer_class=ChatMessageSerializer)
    def messages(self, request, pk=None):
        session = self.get_object()
        queryset = session.messages.order_by("-created_at", "-id")
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
