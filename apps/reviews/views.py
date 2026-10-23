from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated

from .models import Review
from .serializers import ReviewSerializer


class ReviewViewSet(viewsets.ModelViewSet):
    """Отзывы: list свои (написал + получил), update/destroy — только автору."""

    serializer_class = ReviewSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Генерация OpenAPI-схемы идёт с AnonymousUser — отдаём пустой qs.
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()

        user = self.request.user
        if self.action in ("update", "partial_update", "destroy"):
            # Редактировать/удалять — только отзывы, которые юзер сам написал.
            return Review.objects.filter(from_user=user).select_related(
                "from_user", "to_user"
            )
        # list/retrieve: отзывы, которые я оставил ИЛИ которые оставили мне.
        return Review.objects.filter(
            Q(from_user=user) | Q(to_user=user)
        ).select_related("from_user", "to_user")

    def perform_create(self, serializer):
        # Гонка дублей: два конкурентных POST проходят exists()-проверку в
        # validate, второй роняет UniqueConstraint → IntegrityError → 500.
        try:
            with transaction.atomic():
                serializer.save(from_user=self.request.user)
        except IntegrityError as error:
            raise ValidationError(
                {"session": "Отзыв по этой сессии уже оставлен."}
            ) from error
