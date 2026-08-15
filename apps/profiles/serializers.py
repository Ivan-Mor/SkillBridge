from rest_framework import serializers

from .models import UserProfile, UserSkill


class UserProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = [
            "id",
            "email",
            "avatar",
            "avatar_url",
            "bio",
            "country",
            "friends",
            "avg_rating",
            "reviews_count",
        ]
        read_only_fields = [
            "id",
            "email",
            "avatar_url",
            "friends",
            "avg_rating",
            "reviews_count",
        ]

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

    def validate(self, attrs):
        # UniqueConstraint(user, skill, type) НЕ валидируется DRF автоматически
        # (составной unique + user подставляется в perform_create, не от клиента).
        # Проверяем явно при create — иначе дубликат дойдёт до БД → IntegrityError.
        if self.instance is None:
            request = self.context["request"]
            if UserSkill.objects.filter(
                user=request.user, skill=attrs["skill"], type=attrs["type"]
            ).exists():
                raise serializers.ValidationError(
                    {"skill": "Этот навык уже добавлен с таким типом."}
                )
        return attrs
