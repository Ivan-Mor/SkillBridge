from rest_framework import serializers

from .models import Certificate


class CertificateSerializer(serializers.ModelSerializer):
    user = serializers.EmailField(source="user.email", read_only=True)
    skill_title = serializers.CharField(source="skill.title", read_only=True)
    skill_category = serializers.CharField(source="skill.category", read_only=True)

    class Meta:
        model = Certificate
        fields = [
            "id",
            "user",
            "skill",
            "skill_title",
            "skill_category",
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
            "skill_category",
        ]
