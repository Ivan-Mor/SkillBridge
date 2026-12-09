from django.conf import settings
from django.db import models


class Notification(models.Model):
    """Уведомление пользователя."""

    class Type(models.TextChoices):
        FRIEND_REQUEST = "FRIEND_REQUEST", "Заявка в друзья"
        SKILL_REQUEST_APPROVED = "SKILL_REQUEST_APPROVED", "Заявка на навык одобрена"
        SKILL_REQUEST_REJECTED = "SKILL_REQUEST_REJECTED", "Заявка на навык отклонена"
        NEW_MATCH = "NEW_MATCH", "Новый мэтч"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name="Получатель",
    )
    type = models.CharField(
        max_length=30,
        choices=Type.choices,
        verbose_name="Тип уведомления",
    )
    payload = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Дополнительные данные",
    )
    is_read = models.BooleanField(
        default=False,
        verbose_name="Прочитано",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата создания",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Уведомление"
        verbose_name_plural = "Уведомления"

    def __str__(self):
        return f"{self.get_type_display()} → {self.recipient.email}"


class MatchSnapshot(models.Model):
    """Последний сохранённый список мэтчей пользователя."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="match_snapshot",
        verbose_name="Пользователь",
    )
    candidate_ids = models.JSONField(
        default=list,
        blank=True,
        verbose_name="ID кандидатов",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Дата обновления",
    )

    def __str__(self):
        return f"Снимок мэтчей: {self.user.email}"
