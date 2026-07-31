from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    """Профиль пользователя. OneToOne к User, аватар в S3."""

    class Country(models.TextChoices):
        RU = "RU", "Россия"
        US = "US", "США"
        KZ = "KZ", "Казахстан"
        BY = "BY", "Беларусь"
        UA = "UA", "Украина"
        OTHER = "OTHER", "Другое"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    avatar = models.ImageField(upload_to="avatars/", blank=True, verbose_name="Аватар")
    bio = models.TextField(blank=True, verbose_name="О себе")
    country = models.CharField(
        max_length=10,
        choices=Country.choices,
        default=Country.OTHER,
        verbose_name="Страна",
    )
    friends = models.ManyToManyField(
        "self",
        symmetrical=False,
        blank=True,
        verbose_name="Друзья",
        related_name="friend_of",
    )

    class Meta:
        verbose_name = "Профиль"
        verbose_name_plural = "Профили"

    def __str__(self):
        return f"Профиль: {self.user.email}"
