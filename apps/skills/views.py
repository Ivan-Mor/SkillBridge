from django.db import transaction
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.filters import SearchFilter
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet, ReadOnlyModelViewSet

from accounts.models import User
from certificates.permissions import IsModerator

from .models import Skill, SkillRequest
from .serializers import SkillRequestSerializer, SkillSerializer


class SkillViewSet(ReadOnlyModelViewSet):
    """
    Read-only справочник навыков: list/retrieve.

    Фильтр: ?category=PROGRAMMING. Поиск: ?search=python (по title/description).
    """

    queryset = Skill.objects.all()
    serializer_class = SkillSerializer
    # Публичный эндпоинт (справочник нужен при регистрации) — игнорируем
    # Authorization и разрешаем всем. См. правило из Task 1.4.
    authentication_classes: list = []
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend, SearchFilter]
    filterset_fields = ["category"]
    search_fields = ["title", "description"]


class SkillRequestViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    GenericViewSet,
):
    """
    Заявки на новый навык.

    list/create/retrieve — свои заявки. Модератор на retrieve/approve/reject
    видит все заявки (иначе нельзя одобрить чужой pk). Список даже у
    модератора — только свои; очередь модерации — admin или retrieve по pk.
    """

    serializer_class = SkillRequestSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["status", "category"]

    def get_queryset(self):
        qs = SkillRequest.objects.select_related("user", "reviewed_by")
        user = self.request.user

        if self.action == "moderation":
            return qs.filter(status=SkillRequest.Status.PENDING)

        if self.action in ("retrieve", "approve", "reject") and user.role in (
            User.Role.MODERATOR,
            User.Role.ADMIN,
        ):
            return qs

        return qs.filter(user=user)

    def get_permissions(self):
        if self.action in ("approve", "reject", "moderation"):
            return [IsAuthenticated(), IsModerator()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(
        detail=False,
        methods=["get"],
        url_path="moderation",
        permission_classes=[IsModerator],
    )
    def moderation(self, request):
        queryset = self.get_queryset()
        queryset = self.filter_queryset(queryset)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def approve(self, request, pk=None):
        skill_request = self.get_object()
        if skill_request.status == SkillRequest.Status.APPROVED:
            return Response(status=status.HTTP_200_OK)

        skill = Skill.objects.filter(title__iexact=skill_request.title).first()
        if skill is None:
            Skill.objects.get_or_create(
                title=skill_request.title,
                defaults={"category": skill_request.category},
            )

        skill_request.status = SkillRequest.Status.APPROVED
        skill_request.reviewed_by = request.user
        skill_request.reviewed_at = timezone.now()
        skill_request.save(update_fields=["status", "reviewed_by", "reviewed_at"])
        return Response(status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        skill_request = self.get_object()
        if skill_request.status == SkillRequest.Status.REJECTED:
            return Response(status=status.HTTP_200_OK)

        skill_request.status = SkillRequest.Status.REJECTED
        skill_request.reviewed_by = request.user
        skill_request.reviewed_at = timezone.now()
        skill_request.save(update_fields=["status", "reviewed_by", "reviewed_at"])
        return Response(status=status.HTTP_200_OK)
