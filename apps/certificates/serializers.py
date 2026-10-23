from rest_framework import serializers

from .models import Certificate


class CertificateSerializer(serializers.ModelSerializer):
    user = serializers.EmailField(
        source="user.email",
        read_only=True,
    )

    skill_title = serializers.CharField(
        source="skill.title",
        read_only=True,
    )

    skill_categories = serializers.SlugRelatedField(
        source="skill.categories",
        slug_field="slug",
        many=True,
        read_only=True,
    )

    class Meta:
        model = Certificate

        fields = [
            "id",
            "user",
            "skill",
            "skill_title",
            "skill_categories",
            "file",
            "is_verified",
            "verified_at",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "user",
            "is_verified",
            "verified_at",
            "created_at",
            "skill_title",
            "skill_categories",
        ]

    def validate(self, attrs):
        instance = self.instance

        if instance and instance.is_verified:
            raise serializers.ValidationError(
                "Подтверждённый сертификат нельзя изменять."
            )

        if instance and "skill" in attrs:
            skill = attrs["skill"]

            if (
                Certificate.objects.filter(
                    user=self.context["request"].user,
                    skill=skill,
                )
                .exclude(
                    pk=instance.pk,
                )
                .exists()
            ):
                raise serializers.ValidationError(
                    {"skill": ("У вас уже есть сертификат для этого навыка.")}
                )

        return attrs
