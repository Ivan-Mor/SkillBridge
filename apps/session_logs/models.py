from django.conf import settings
from django.db import models


class SessionLog(models.Model):
    """HTTP-MVP сессии обмена навыком (без WebRTC)."""

    class Status(models.TextChoices):
        OFFERED = "OFFERED", "Предложена"
        ACCEPTED = "ACCEPTED", "Принята"
        RATING_PENDING = "RATING_PENDING", "Ожидает подтверждения"
        COMPLETED = "COMPLETED", "Завершена"
        CANCELLED = "CANCELLED", "Отменена"

    mentor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sessions_as_mentor",
        verbose_name="Ментор",
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sessions_as_student",
        verbose_name="Ученик",
    )
    skill = models.ForeignKey(
        "skills.Skill",
        on_delete=models.CASCADE,
        related_name="session_logs",
        verbose_name="Навык",
    )
    offered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="session_offers",
        verbose_name="Кто предложил",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OFFERED,
        verbose_name="Статус",
    )
    mentor_confirmed = models.BooleanField(
        default=False, verbose_name="Ментор подтвердил"
    )
    student_confirmed = models.BooleanField(
        default=False, verbose_name="Ученик подтвердил"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создана")
    ended_at = models.DateTimeField(null=True, blank=True, verbose_name="Завершена")

    class Meta:
        verbose_name = "Сессия"
        verbose_name_plural = "Сессии"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["mentor"]),
            models.Index(fields=["student"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"{self.mentor.email} → {self.student.email} [{self.status}]"


class ChatMessage(models.Model):
    """Сообщение чата сессии. Пишется только через WebSocket."""

    BODY_MAX_LENGTH = 2000

    session = models.ForeignKey(
        SessionLog,
        on_delete=models.CASCADE,
        related_name="messages",
        verbose_name="Сессия",
    )
    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_messages",
        verbose_name="Автор",
    )
    body = models.CharField(max_length=BODY_MAX_LENGTH, verbose_name="Текст")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")

    class Meta:
        verbose_name = "Сообщение чата"
        verbose_name_plural = "Сообщения чата"
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["session", "created_at"]),
        ]

    def __str__(self):
        return f"{self.from_user_id} @ {self.session_id}: {self.body[:40]}"
