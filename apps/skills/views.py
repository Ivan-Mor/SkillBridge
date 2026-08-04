from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter
from rest_framework.permissions import AllowAny
from rest_framework.viewsets import ReadOnlyModelViewSet

from .models import Skill
from .serializers import SkillSerializer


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
