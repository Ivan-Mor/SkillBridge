from django.db.models import Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Certificate
from .permissions import IsModerator, IsOwner
from .serializers import CertificateSerializer


class CertificateViewSet(viewsets.ModelViewSet):
    serializer_class = CertificateSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """
        Пользователь видит:
        - свои сертификаты;
        - чужие, если они подтверждены.
        """
        return Certificate.objects.filter(
            Q(user=self.request.user) | Q(is_verified=True)
        ).select_related(
            "user",
            "skill",
            "verified_by",
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def get_permissions(self):
        if self.action in ["list", "create"]:
            permission_classes = [IsAuthenticated]

        elif self.action == "retrieve":
            permission_classes = [IsAuthenticated]

        elif self.action in ["update", "partial_update"]:
            permission_classes = [IsAuthenticated, IsOwner]

        elif self.action == "destroy":
            permission_classes = [IsAuthenticated]

        elif self.action in ["verify", "reject"]:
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
