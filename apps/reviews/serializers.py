from rest_framework import serializers

from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    """Отзыв. to_user — writable (кому отзыв), from_user — от сервера (request.user)."""

    from_user_email = serializers.CharField(source="from_user.email", read_only=True)
    to_user_email = serializers.CharField(source="to_user.email", read_only=True)

    class Meta:
        model = Review
        fields = (
            "id",
            "from_user",
            "to_user",
            "rating",
            "comment",
            "created_at",
            "from_user_email",
            "to_user_email",
        )
        read_only_fields = (
            "id",
            "from_user",
            "created_at",
            "from_user_email",
            "to_user_email",
        )

    def validate(self, attrs):
        request_user = self.context["request"].user
        if attrs["to_user"] == request_user:
            raise serializers.ValidationError(
                {"to_user": "Нельзя оставить отзыв самому себе."}
            )
        # UniqueConstraint(from_user, to_user) DRF сам не валидирует:
        # from_user подставляется в perform_create, не от клиента.
        if (
            self.instance is None
            and Review.objects.filter(
                from_user=request_user, to_user=attrs["to_user"]
            ).exists()
        ):
            raise serializers.ValidationError(
                {"to_user": "Отзыв этому пользователю уже оставлен."}
            )
        return attrs
