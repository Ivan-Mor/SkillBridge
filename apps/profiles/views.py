from django.db import IntegrityError, models, transaction
from django.db.models import Prefetch
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from certificates.models import Certificate
from certificates.permissions import IsOwner

from .models import FriendRequest, FriendRequestDirection, UserProfile, UserSkill
from .serializers import (
    FriendRequestSerializer,
    FriendSerializer,
    UserProfileSerializer,
    UserSkillSerializer,
)


def _side_blocked(friend_request):
    """Заблокирована ли одна из сторон заявки (блок мог прийти позже)."""
    return friend_request.from_user.is_blocked or friend_request.to_user.is_blocked


class UserProfileViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Профили пользователей.

    list/retrieve — все авторизованные (каталог профилей).
    update/partial_update — только свой профиль (IsOwner → 403).
    Профиль создаётся сигналом вместе с юзером и живёт, пока жив
    аккаунт, поэтому create/destroy отключены (405).
    """

    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Prefetch verified-сертификатов: поле certificates сериализатора
        # читает их без доп. запросов (иначе N+1 на list).
        return (
            UserProfile.objects.select_related("user")
            .prefetch_related(
                Prefetch(
                    "user__certificates",
                    queryset=Certificate.objects.filter(is_verified=True)
                    .select_related("skill")
                    .order_by("-created_at"),
                    to_attr="verified_certificates",
                )
            )
            .all()
        )

    def get_permissions(self):
        if self.action in ("update", "partial_update"):
            return [IsAuthenticated(), IsOwner()]
        return [IsAuthenticated()]


class UserSkillViewSet(viewsets.ModelViewSet):
    """CRUD навыков текущего юзера. Юзер видит/редактирует только свои."""

    serializer_class = UserSkillSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Генерация OpenAPI-схемы идёт с AnonymousUser — отдаём пустой qs.
        if getattr(self, "swagger_fake_view", False):
            return UserSkill.objects.none()

        # Только свои UserSkills → retrieve/update/delete чужого даст 404.
        return (
            UserSkill.objects.filter(user=self.request.user)
            .select_related("user", "skill")
            .prefetch_related("skill__categories")
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class FriendViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """API друзей текущего пользователя."""

    serializer_class = FriendSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = "user_id"
    lookup_url_kwarg = "user_id"

    def get_queryset(self):
        # Генерация OpenAPI-схемы идёт с AnonymousUser — отдаём пустой qs.
        if getattr(self, "swagger_fake_view", False):
            return UserProfile.objects.none()

        # order_by обязателен: пагинация по неупорядоченному queryset
        # даёт UnorderedObjectListWarning и нестабильные страницы.
        return (
            UserProfile.objects.filter(
                friend_of=self.request.user.profile,
            )
            .select_related("user")
            .order_by("pk")
            .distinct()
        )

    @extend_schema(summary="Список друзей текущего пользователя")
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(
        summary="Удалить друга",
        description="Удаляет дружбу в обе стороны. 404 — не в друзьях.",
        request=None,
        responses={204: None},
    )
    def destroy(self, request, *args, **kwargs):
        friend_profile = self.get_object()
        current_profile = request.user.profile

        current_profile.friends.remove(friend_profile)
        friend_profile.friends.remove(current_profile)

        return Response(status=status.HTTP_204_NO_CONTENT)


class FriendRequestViewSet(viewsets.GenericViewSet):
    """API заявок в друзья."""

    serializer_class = FriendRequestSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Генерация OpenAPI-схемы идёт с AnonymousUser — отдаём пустой qs.
        if getattr(self, "swagger_fake_view", False):
            return FriendRequest.objects.none()

        user = self.request.user

        # Свежие заявки сверху; без order_by пагинация нестабильна.
        return (
            FriendRequest.objects.filter(
                models.Q(from_user=user) | models.Q(to_user=user)
            )
            .select_related("from_user", "to_user")
            .order_by("-created_at")
        )

    @extend_schema(
        summary="Список заявок в друзья",
        description=(
            "Заявки текущего пользователя (входящие и исходящие), "
            "пагинировано. Без direction — все; некорректное значение — 400."
        ),
        parameters=[
            OpenApiParameter(
                "direction",
                enum=FriendRequestDirection.values,
                description="Входящие (incoming) или исходящие (outgoing).",
            ),
        ],
    )
    def list(self, request):
        direction = request.query_params.get("direction")

        queryset = self.get_queryset()

        if direction == FriendRequestDirection.INCOMING:
            queryset = queryset.filter(to_user=request.user)
        elif direction == FriendRequestDirection.OUTGOING:
            queryset = queryset.filter(from_user=request.user)
        elif direction is not None:
            return Response(
                {
                    "direction": "Допустимые значения: "
                    f"{FriendRequestDirection.INCOMING}, "
                    f"{FriendRequestDirection.OUTGOING}."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)

        return Response(serializer.data)

    @extend_schema(
        summary="Отправить заявку в друзья",
        description=(
            "Создаёт PENDING-заявку. Уже существующему другу (400), "
            "заблокированному пользователю (400), самому себе (400). "
            "Если встречная заявка уже ожидает — она принимается, "
            "пользователи становятся друзьями (201)."
        ),
        request=FriendRequestSerializer,
        responses={201: FriendRequestSerializer},
    )
    @transaction.atomic
    def create(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        to_user = serializer.validated_data["to_user"]

        # Лочим оба профиля в порядке pk (исключаем deadlock): сериализатор
        # проверял дружбу и дубликаты без лока — перепроверяем состояние под ним.
        locked_profiles = {
            profile.user_id: profile
            for profile in UserProfile.objects.select_for_update()
            .filter(user__in=[request.user, to_user])
            .order_by("pk")
        }
        current_profile = locked_profiles[request.user.id]
        target_profile = locked_profiles[to_user.id]

        if current_profile.friends.filter(pk=target_profile.pk).exists():
            return Response(
                {"to_user": "Пользователь уже у вас в друзьях."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        reciprocal_request = (
            FriendRequest.objects.select_for_update()
            .filter(
                from_user=to_user,
                to_user=request.user,
                status=FriendRequest.Status.PENDING,
            )
            .first()
        )

        if reciprocal_request:
            reciprocal_request.status = FriendRequest.Status.ACCEPTED
            reciprocal_request.save(update_fields=["status", "updated_at"])

            current_profile.friends.add(target_profile)
            target_profile.friends.add(current_profile)

            return Response(
                FriendRequestSerializer(
                    reciprocal_request,
                    context={"request": request},
                ).data,
                status=status.HTTP_201_CREATED,
            )

        try:
            # Внутренний atomic — savepoint: при гонке дублей (частичный
            # unique constraint) откатываемся к этому моменту и отвечаем
            # 400 вместо необработанного IntegrityError → 500.
            with transaction.atomic():
                friend_request = serializer.save(from_user=request.user)
        except IntegrityError:
            return Response(
                {"to_user": "Заявка этому пользователю уже отправлена."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            self.get_serializer(friend_request).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        summary="Принять заявку",
        description=(
            "Только получатель (иначе 403) и только PENDING-заявку "
            "(иначе 400). Создаёт дружбу в обе стороны."
        ),
        request=None,
        responses={200: FriendRequestSerializer},
    )
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def accept(self, request, pk=None):
        friend_request = self.get_object()

        if friend_request.to_user != request.user:
            return Response(
                {"detail": "Только получатель может принять заявку."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Перечитываем под локом: параллельный accept/decline/cancel
        # того же объекта не пройдёт мимо проверки статуса.
        friend_request = FriendRequest.objects.select_for_update().get(
            pk=friend_request.pk
        )

        if friend_request.status != FriendRequest.Status.PENDING:
            return Response(
                {"detail": "Можно принять только ожидающую заявку."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Блок мог прийти после отправки заявки (KAN-114 режет только
        # логин/refresh) — дружбу с заблокированной стороной не создаём.
        if _side_blocked(friend_request):
            return Response(
                {"detail": "Одна из сторон заявки заблокирована."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        friend_request.status = FriendRequest.Status.ACCEPTED
        friend_request.save(update_fields=["status", "updated_at"])

        current_profile = request.user.profile
        sender_profile = friend_request.from_user.profile

        current_profile.friends.add(sender_profile)
        sender_profile.friends.add(current_profile)

        return Response(self.get_serializer(friend_request).data)

    @extend_schema(
        summary="Отклонить заявку",
        description="Только получатель (403) и только PENDING (400).",
        request=None,
        responses={200: FriendRequestSerializer},
    )
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def decline(self, request, pk=None):
        friend_request = self.get_object()

        if friend_request.to_user != request.user:
            return Response(
                {"detail": "Только получатель может отклонить заявку."},
                status=status.HTTP_403_FORBIDDEN,
            )

        friend_request = FriendRequest.objects.select_for_update().get(
            pk=friend_request.pk
        )

        if friend_request.status != FriendRequest.Status.PENDING:
            return Response(
                {"detail": "Можно отклонить только ожидающую заявку."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Как в accept: блок после отправки заявки замораживает её
        # решение до разблокировки.
        if _side_blocked(friend_request):
            return Response(
                {"detail": "Одна из сторон заявки заблокирована."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        friend_request.status = FriendRequest.Status.DECLINED
        friend_request.save(update_fields=["status", "updated_at"])

        return Response(self.get_serializer(friend_request).data)

    @extend_schema(
        summary="Отменить свою заявку",
        description=(
            "Только отправитель (403) и только PENDING (400). "
            "Ставит CANCELLED — отличимо от отказа получателем (DECLINED)."
        ),
        request=None,
        responses={200: FriendRequestSerializer},
    )
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def cancel(self, request, pk=None):
        friend_request = self.get_object()

        if friend_request.from_user != request.user:
            return Response(
                {"detail": "Только отправитель может отменить заявку."},
                status=status.HTTP_403_FORBIDDEN,
            )

        friend_request = FriendRequest.objects.select_for_update().get(
            pk=friend_request.pk
        )

        if friend_request.status != FriendRequest.Status.PENDING:
            return Response(
                {"detail": "Можно отменить только ожидающую заявку."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # CANCELLED, а не DECLINED: отмена отправителем неотличима
        # от отказа получателем в статистике/фильтрах.
        friend_request.status = FriendRequest.Status.CANCELLED
        friend_request.save(update_fields=["status", "updated_at"])

        return Response(self.get_serializer(friend_request).data)
