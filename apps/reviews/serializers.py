from rest_framework import serializers

from session_logs.models import SessionLog

from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    """Отзыв по сессии. to_user и session — writable, from_user — request.user."""

    from_user_email = serializers.CharField(source="from_user.email", read_only=True)
    to_user_email = serializers.CharField(source="to_user.email", read_only=True)

    class Meta:
        model = Review
        fields = (
            "id",
            "from_user",
            "to_user",
            "session",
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

        if self.instance is not None:
            # Редактирование (PATCH/PUT): пара to_user/session неизменяема,
            # остальные проверки создания здесь не нужны. attrs при partial
            # содержит только переданные поля — attrs["to_user"] падало бы
            # с KeyError → 500.
            for field in ("to_user", "session"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError(
                        {field: "Это поле нельзя менять после создания отзыва."}
                    )
            return attrs

        to_user = attrs["to_user"]
        session = attrs["session"]

        if to_user == request_user:
            raise serializers.ValidationError(
                {"to_user": "Нельзя оставить отзыв самому себе."}
            )

        participants = {session.mentor_id, session.student_id}
        if request_user.pk not in participants:
            raise serializers.ValidationError(
                {"session": "Вы не участник этой сессии."}
            )

        peer_id = (
            session.student_id
            if request_user.pk == session.mentor_id
            else session.mentor_id
        )
        if to_user.pk != peer_id:
            raise serializers.ValidationError(
                {"to_user": "Отзыв можно оставить только партнёру по сессии."}
            )

        if session.status != SessionLog.Status.RATING_PENDING:
            raise serializers.ValidationError(
                {"session": "Отзыв можно оставить только после окончания сессии."}
            )

        # UniqueConstraint(from_user, to_user, session) DRF сам не валидирует:
        # from_user подставляется в perform_create.
        if (
            self.instance is None
            and Review.objects.filter(from_user=request_user, session=session).exists()
        ):
            raise serializers.ValidationError(
                {"session": "Отзыв по этой сессии уже оставлен."}
            )
        return attrs
