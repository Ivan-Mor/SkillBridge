from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Review(models.Model):
    """Отзыв одного юзера о другом. Rating 1-5. Пара from→to уникальна."""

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
        indexes = [models.Index(fields=["to_user"])]
        constraints = [
            # TODO: В будущем, при внедрении session FK, этот constraint нужно будет
            # расширить до fields=['from_user', 'to_user', 'session']
            models.UniqueConstraint(
                fields=["from_user", "to_user"],
                name="uniq_review_from_to",
            ),
        ]

    def __str__(self):
        return f"{self.from_user.email} → {self.to_user.email}: {self.rating}/5"
