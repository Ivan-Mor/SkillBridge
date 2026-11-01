from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.filters import SearchFilter
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet, ReadOnlyModelViewSet

from accounts.models import User
from certificates.permissions import IsModerator

from .filters import SkillFilter
from .models import Category, Skill, SkillRequest
from .serializers import SkillRequestSerializer, SkillSerializer


def _category_slug(text):
    """Slug категории из свободного текста заявки: «Web Dev» -> WEB-DEV,
    «Дизайн» -> ДИЗАЙН (allow_unicode: иначе весь кириллический ввод
    склеивался в OTHER)."""
    return slugify(text.strip(), allow_unicode=True).upper() or "OTHER"


def _require_pending(skill_request):
    """Модерация меняет статус только из PENDING — иначе 400."""
    if skill_request.status != SkillRequest.Status.PENDING:
        raise ValidationError(
            {"status": f"Ожидался статус PENDING, сейчас {skill_request.status}."}
        )


class SkillViewSet(ReadOnlyModelViewSet):
    """
    Read-only справочник навыков: list/retrieve.

    Фильтр: ?category=SLUG категории (slug, например PROGRAMMING;
    несколько — через запятую: ?category=PROGRAMMING,DESIGN).
    Поиск: ?search=python (по title/description).
    """

    queryset = Skill.objects.prefetch_related("categories")
    serializer_class = SkillSerializer
    # Публичный эндпоинт (справочник нужен при регистрации): игнорируем
    # Authorization и разрешаем всем.
    authentication_classes: list = []
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend, SearchFilter]
    filterset_class = SkillFilter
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
    модератора — только свои; очередь PENDING-заявок — GET /moderation/
    (модератор/админ).
    """

    serializer_class = SkillRequestSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["status", "category"]

    def get_queryset(self):
        # Генерация OpenAPI-схемы идёт с AnonymousUser — отдаём пустой qs.
        if getattr(self, "swagger_fake_view", False):
            return SkillRequest.objects.none()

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

    @extend_schema(
        summary="Очередь модерации: PENDING-заявки",
        description="Все ожидающие заявки (модератор/админ). Пагинировано.",
    )
    @action(detail=False, methods=["get"], url_path="moderation")
    def moderation(self, request):
        queryset = self.get_queryset()
        queryset = self.filter_queryset(queryset)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @extend_schema(
        summary="Одобрить заявку",
        description=(
            'Только из PENDING (иначе 400 {"status": ...}). Создаёт/переиспользует '
            "скилл и категорию, возвращает пустое тело 200."
        ),
        request=None,
        responses={200: None},
    )
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def approve(self, request, pk=None):
        skill_request = self.get_object()

        # Лочим заявку: параллельное решение второго модератора не пройдёт
        # мимо проверки статуса.
        skill_request = SkillRequest.objects.select_for_update().get(
            pk=skill_request.pk
        )
        _require_pending(skill_request)

        # get_or_create с iexact-поиском переиспользует существующий скилл
        # (без учёта регистра) и integrity-safe под concurrent-вставкой.
        skill, _ = Skill.objects.get_or_create(
            title__iexact=skill_request.title,
            defaults={"title": skill_request.title},
        )

        # Категории создаются свободно в момент approve (get_or_create по slug).
        category, _ = Category.objects.get_or_create(
            slug=_category_slug(skill_request.category),
            defaults={"title": skill_request.category.strip()},
        )
        skill.categories.add(category)

        skill_request.status = SkillRequest.Status.APPROVED
        skill_request.reviewed_by = request.user
        skill_request.reviewed_at = timezone.now()
        skill_request.save(update_fields=["status", "reviewed_by", "reviewed_at"])
        return Response(status=status.HTTP_200_OK)

    @extend_schema(
        summary="Отклонить заявку",
        description='Только из PENDING (иначе 400 {"status": ...}). Пустое тело 200.',
        request=None,
        responses={200: None},
    )
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def reject(self, request, pk=None):
        skill_request = self.get_object()

        skill_request = SkillRequest.objects.select_for_update().get(
            pk=skill_request.pk
        )
        _require_pending(skill_request)

        skill_request.status = SkillRequest.Status.REJECTED
        skill_request.reviewed_by = request.user
        skill_request.reviewed_at = timezone.now()
        skill_request.save(update_fields=["status", "reviewed_by", "reviewed_at"])
        return Response(status=status.HTTP_200_OK)
