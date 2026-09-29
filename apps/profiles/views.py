from django.db import models
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import FriendRequest, UserProfile, UserSkill
from .serializers import (
    FriendRequestSerializer,
    FriendSerializer,
    UserProfileSerializer,
    UserSkillSerializer,
)


class UserProfileViewSet(viewsets.ModelViewSet):
    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return UserProfile.objects.select_related("user").all()

    def perform_create(self, serializer):
        # Профиль привязывается к текущему юзеру
        serializer.save(user=self.request.user)


class UserSkillViewSet(viewsets.ModelViewSet):
    """CRUD навыков текущего юзера. Юзер видит/редактирует только свои."""

    serializer_class = UserSkillSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Только свои UserSkills → retrieve/update/delete чужого даст 404.
        return UserSkill.objects.filter(user=self.request.user).select_related(
            "user", "skill"
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class FriendViewSet(viewsets.GenericViewSet):
    """API друзей текущего пользователя."""

    serializer_class = FriendSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = "user_id"
    lookup_url_kwarg = "user_id"

    def get_queryset(self):
        return (
            UserProfile.objects.filter(
                friend_of=self.request.user.profile,
            )
            .select_related("user")
            .distinct()
        )

    def list(self, request):
        serializer = self.get_serializer(self.get_queryset(), many=True)
        return Response(serializer.data)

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
        user = self.request.user

        return FriendRequest.objects.filter(
            models.Q(from_user=user) | models.Q(to_user=user)
        ).select_related("from_user", "to_user")

    def list(self, request):
        direction = request.query_params.get("direction")

        queryset = self.get_queryset()

        if direction == "incoming":
            queryset = queryset.filter(to_user=request.user)
        elif direction == "outgoing":
            queryset = queryset.filter(from_user=request.user)
        elif direction is not None:
            return Response(
                {"direction": "Допустимые значения: incoming, outgoing."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = self.get_serializer(queryset, many=True)

        return Response(serializer.data)

    def create(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        to_user = serializer.validated_data["to_user"]

        reciprocal_request = FriendRequest.objects.filter(
            from_user=to_user,
            to_user=request.user,
            status=FriendRequest.Status.PENDING,
        ).first()

        if reciprocal_request:
            reciprocal_request.status = FriendRequest.Status.ACCEPTED
            reciprocal_request.save(update_fields=["status", "updated_at"])

            current_profile = request.user.profile
            target_profile = to_user.profile

            current_profile.friends.add(target_profile)
            target_profile.friends.add(current_profile)

            return Response(
                FriendRequestSerializer(
                    reciprocal_request,
                    context={"request": request},
                ).data,
                status=status.HTTP_201_CREATED,
            )

        friend_request = serializer.save(from_user=request.user)

        return Response(
            self.get_serializer(friend_request).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        friend_request = self.get_object()

        if friend_request.to_user != request.user:
            return Response(
                {"detail": "Только получатель может принять заявку."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if friend_request.status != FriendRequest.Status.PENDING:
            return Response(
                {"detail": "Можно принять только ожидающую заявку."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        friend_request.status = FriendRequest.Status.ACCEPTED
        friend_request.save(update_fields=["status", "updated_at"])

        current_profile = request.user.profile
        sender_profile = friend_request.from_user.profile

        current_profile.friends.add(sender_profile)
        sender_profile.friends.add(current_profile)

        return Response(self.get_serializer(friend_request).data)

    @action(detail=True, methods=["post"])
    def decline(self, request, pk=None):
        friend_request = self.get_object()

        if friend_request.to_user != request.user:
            return Response(
                {"detail": "Только получатель может отклонить заявку."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if friend_request.status != FriendRequest.Status.PENDING:
            return Response(
                {"detail": "Можно отклонить только ожидающую заявку."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        friend_request.status = FriendRequest.Status.DECLINED
        friend_request.save(update_fields=["status", "updated_at"])

        return Response(self.get_serializer(friend_request).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        friend_request = self.get_object()

        if friend_request.from_user != request.user:
            return Response(
                {"detail": "Только отправитель может отменить заявку."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if friend_request.status != FriendRequest.Status.PENDING:
            return Response(
                {"detail": "Можно отменить только ожидающую заявку."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        friend_request.status = FriendRequest.Status.DECLINED
        friend_request.save(update_fields=["status", "updated_at"])

        return Response(self.get_serializer(friend_request).data)
