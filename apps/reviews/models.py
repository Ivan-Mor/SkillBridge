from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction


class Review(models.Model):
    """Отзыв участника сессии о партнёре. Rating 1-5. Уникален в рамках сессии."""

    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews_given",
        verbose_name="Автор",
    )
    to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews_received",
        verbose_name="Получатель",
    )
    session = models.ForeignKey(
        "session_logs.SessionLog",
        on_delete=models.CASCADE,
        related_name="reviews",
        verbose_name="Сессия",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="Рейтинг",
    )
    comment = models.TextField(blank=True, verbose_name="Комментарий")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")

    class Meta:
        verbose_name = "Отзыв"
        verbose_name_plural = "Отзывы"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["to_user"]),
            models.Index(fields=["session"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["from_user", "to_user", "session"],
                name="uniq_review_from_to_session",
            ),
        ]

    def __str__(self):
        return f"{self.from_user.email} → {self.to_user.email}: {self.rating}/5"

    def save(self, *args, **kwargs):
        # post_save у Django идёт уже после INSERT, вне atomic. Один atomic
        # на save + сигналы: avg_rating и bump поколения (on_commit) в одной
        # транзакции, иначе on_commit сработает сразу — до UPDATE рейтинга.
        with transaction.atomic():
            super().save(*args, **kwargs)
