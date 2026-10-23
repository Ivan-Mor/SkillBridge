from django.conf import settings
from django.db import models

from skills.models import Skill

from .storages import private_media_storage


class Certificate(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="certificates",
        verbose_name="Пользователь",
    )

    skill = models.ForeignKey(
        Skill,
        on_delete=models.CASCADE,
        related_name="certificates",
        verbose_name="Навык",
    )

    file = models.ImageField(
        upload_to="certificates/",
        storage=private_media_storage,  # приватно: подписанные URL
        verbose_name="Сертификат",
    )

    is_verified = models.BooleanField(
        default=False,
        verbose_name="Подтвержден",
    )

    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_certificates",
        verbose_name="Проверил",
    )

    verified_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Дата проверки",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Создан",
    )

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["user", "skill"],
                name="uniq_user_skill_certificate",
            )
        ]

        verbose_name = "Сертификат"

        verbose_name_plural = "Сертификаты"

    def __str__(self):
        status = "✓" if self.is_verified else "✗"
        return f"{self.user.email} — {self.skill.title} ({status})"
