from rest_framework import serializers


class BaseModelSerializer(serializers.ModelSerializer):
    """Базовый сериализатор: id + created_at + updated_at только для чтения."""

    class Meta:
        abstract = True
        fields = ["id", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class DetailSerializer(serializers.Serializer):
    """Типовой ответ {"detail": "..."} (logout, activate, password reset)."""

    detail = serializers.CharField(read_only=True)


class HealthSerializer(serializers.Serializer):
    """Ответ healthcheck: {"status": "ok"}."""

    status = serializers.CharField(read_only=True)
