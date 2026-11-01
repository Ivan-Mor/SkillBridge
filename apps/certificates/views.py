from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Certificate
from .permissions import IsModerator, IsOwner
from .serializers import CertificateSerializer


class CertificateViewSet(viewsets.ModelViewSet):
    serializer_class = CertificateSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Генерация OpenAPI-схемы идёт с AnonymousUser — отдаём пустой qs.
        if getattr(self, "swagger_fake_view", False):
            return Certificate.objects.none()

        user = self.request.user

        if self.action == "list":
            queryset = Certificate.objects.filter(
                user=user,
            )

        elif self.action in ["verify", "reject"]:
            if user.role in (
                user.Role.MODERATOR,
                user.Role.ADMIN,
            ):
                queryset = Certificate.objects.all()
            else:
                queryset = Certificate.objects.filter(
                    Q(user=user) | Q(is_verified=True)
                )

        elif self.action == "destroy":
            if user.role in (
                user.Role.MODERATOR,
                user.Role.ADMIN,
            ):
                queryset = Certificate.objects.all()
            else:
                queryset = Certificate.objects.filter(
                    user=user,
                )

        else:
            queryset = Certificate.objects.filter(Q(user=user) | Q(is_verified=True))

        return queryset.select_related(
            "user",
            "skill",
            "verified_by",
        ).prefetch_related("skill__categories")

    def perform_create(self, serializer):
        # Гонка дублей (user, skill): exists()-проверка в validate не
        # атомарна — второй конкурентный POST ловит констрейнт → 500.
        try:
            with transaction.atomic():
                serializer.save(user=self.request.user)
        except IntegrityError as error:
            raise ValidationError(
                {"skill": "У вас уже есть сертификат для этого навыка."}
            ) from error

    def get_permissions(self):
        if self.action in ["list", "create"]:
            permission_classes = [IsAuthenticated]

        elif self.action == "retrieve":
            permission_classes = [IsAuthenticated]

        elif self.action in ["update", "partial_update"]:
            permission_classes = [IsAuthenticated, IsOwner]

        elif self.action == "destroy":
            permission_classes = [IsAuthenticated]

        elif self.action in ["verify", "reject", "pending"]:
            permission_classes = [IsAuthenticated, IsModerator]

        else:
            permission_classes = [IsAuthenticated]

        return [permission() for permission in permission_classes]

    def destroy(self, request, *args, **kwargs):
        certificate = self.get_object()

        if certificate.user != request.user and request.user.role not in (
            request.user.Role.MODERATOR,
            request.user.Role.ADMIN,
        ):
            return Response(
                {"detail": "У вас нет прав удалить этот сертификат."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["post"], permission_classes=[IsModerator])
    def verify(self, request, pk=None):
        certificate = self.get_object()

        certificate.is_verified = True
        certificate.verified_by = request.user
        certificate.verified_at = timezone.now()

        certificate.save()

        serializer = self.get_serializer(certificate)

        return Response(serializer.data)

    @action(detail=True, methods=["post"], permission_classes=[IsModerator])
    def reject(self, request, pk=None):
        certificate = self.get_object()

        certificate.is_verified = False
        certificate.verified_by = None
        certificate.verified_at = None

        certificate.save()

        serializer = self.get_serializer(certificate)

        return Response(serializer.data)

    @action(
        detail=False,
        methods=["get"],
        url_path="pending",
        permission_classes=[IsAuthenticated, IsModerator],
    )
    def pending(self, request):
        """Очередь модерации: неверифицированные сертификаты всех
        пользователей, старые сверху."""
        queryset = (
            Certificate.objects.filter(is_verified=False)
            .select_related("user", "skill", "verified_by")
            .prefetch_related("skill__categories")
            .order_by("created_at", "pk")
        )

        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
