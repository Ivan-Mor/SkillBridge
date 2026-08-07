from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from .models import UserProfile, UserSkill
from .serializers import UserProfileSerializer, UserSkillSerializer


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
