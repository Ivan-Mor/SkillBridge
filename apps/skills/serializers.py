from rest_framework import serializers

from .models import Skill, SkillRequest


class SkillSerializer(serializers.ModelSerializer):
    """Справочник навыков — только для чтения."""

    categories = serializers.SlugRelatedField(
        slug_field="slug",
        many=True,
        read_only=True,
    )

    class Meta:
        model = Skill
        fields = ("id", "title", "categories", "description", "created_at")
        read_only_fields = fields


class SkillRequestSerializer(serializers.ModelSerializer):
    user = serializers.EmailField(source="user.email", read_only=True)
    reviewed_by = serializers.SlugRelatedField(
        read_only=True,
        slug_field="email",
        allow_null=True,
    )
    user_email = serializers.EmailField(
        source="user.email",
        read_only=True,
    )

    class Meta:
        model = SkillRequest
        fields = (
            "id",
            "user",
            "user_email",
            "title",
            "category",
            "status",
            "reviewed_by",
            "reviewed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "user",
            "user_email",
            "status",
            "reviewed_by",
            "reviewed_at",
            "created_at",
            "updated_at",
        )

    def validate_title(self, value: str) -> str:
        title = value.strip()
        if not title:
            raise serializers.ValidationError("Это поле не может быть пустым.")
        return title

    def validate(self, attrs):
        if self.instance is not None:
            return attrs

        title = attrs["title"]
        user = self.context["request"].user

        if Skill.objects.filter(title__iexact=title).exists():
            raise serializers.ValidationError(
                {"title": "Такой навык уже есть в справочнике."}
            )

        if SkillRequest.objects.filter(
            user=user,
            title__iexact=title,
            status=SkillRequest.Status.PENDING,
        ).exists():
            raise serializers.ValidationError(
                {"title": "У вас уже есть заявка с таким названием."}
            )

        return attrs
