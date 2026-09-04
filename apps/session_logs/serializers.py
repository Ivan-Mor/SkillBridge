from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import ChatMessage, SessionLog

User = get_user_model()

ROLE_MENTOR = "mentor"
ROLE_STUDENT = "student"
ROLE_CHOICES = ((ROLE_MENTOR, "Ментор"), (ROLE_STUDENT, "Ученик"))


class SessionLogSerializer(serializers.ModelSerializer):
    """Create: role + peer + skill. Read: участники и статус."""

    role = serializers.ChoiceField(choices=ROLE_CHOICES, write_only=True)
    peer = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), write_only=True
    )
    mentor_email = serializers.CharField(source="mentor.email", read_only=True)
    student_email = serializers.CharField(source="student.email", read_only=True)
    skill_title = serializers.CharField(source="skill.title", read_only=True)

    class Meta:
        model = SessionLog
        fields = (
            "id",
            "mentor",
            "student",
            "skill",
            "offered_by",
            "status",
            "mentor_confirmed",
            "student_confirmed",
            "created_at",
            "ended_at",
            "mentor_email",
            "student_email",
            "skill_title",
            "role",
            "peer",
        )
        read_only_fields = (
            "id",
            "mentor",
            "student",
            "offered_by",
            "status",
            "mentor_confirmed",
            "student_confirmed",
            "created_at",
            "ended_at",
            "mentor_email",
            "student_email",
            "skill_title",
        )

    def validate(self, attrs):
        if self.instance is not None:
            return attrs

        request_user = self.context["request"].user
        peer = attrs["peer"]
        role = attrs["role"]
        if peer.pk == request_user.pk:
            raise serializers.ValidationError(
                {"peer": "Нельзя создать сессию с самим собой."}
            )
        if not peer.is_active or peer.is_blocked:
            raise serializers.ValidationError(
                {"peer": "Пользователь недоступен для сессии."}
            )

        student = request_user if role == ROLE_STUDENT else peer
        if student.karma_debt > 0:
            raise serializers.ValidationError(
                {"peer": "Нельзя учиться при ненулевом карм-долге."}
            )
        return attrs

    def create(self, validated_data):
        role = validated_data.pop("role")
        peer = validated_data.pop("peer")
        user = self.context["request"].user
        if role == ROLE_MENTOR:
            mentor, student = user, peer
        else:
            mentor, student = peer, user
        return SessionLog.objects.create(
            mentor=mentor,
            student=student,
            skill=validated_data["skill"],
            offered_by=user,
        )


class ChatMessageSerializer(serializers.ModelSerializer):
    """История чата сессии. Только чтение — запись идёт через WS."""

    class Meta:
        model = ChatMessage
        fields = ("id", "from_user", "body", "created_at")
        read_only_fields = fields
