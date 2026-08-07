from rest_framework import serializers

from .models import UserProfile, UserSkill


class UserProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = ["id", "email", "avatar", "avatar_url", "bio", "country", "friends"]
        read_only_fields = ["id", "email", "avatar_url", "friends"]

    def get_avatar_url(self, obj):
        if obj.avatar:
            return obj.avatar.url
        return None


class UserSkillSerializer(serializers.ModelSerializer):
    """Навык пользователя. skill — writable (pk), skill_title/category — для display."""

    skill_title = serializers.CharField(source="skill.title", read_only=True)
    skill_category = serializers.CharField(source="skill.category", read_only=True)

    class Meta:
        model = UserSkill
        fields = (
            "id",
            "skill",
            "type",
            "level",
            "skill_title",
            "skill_category",
            "created_at",
        )
        read_only_fields = ("id", "skill_title", "skill_category", "created_at")
