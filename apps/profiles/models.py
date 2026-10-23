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
    avg_rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0,
        editable=False,
        verbose_name="Средний рейтинг",
    )
    reviews_count = models.PositiveIntegerField(
        default=0,
        editable=False,
        verbose_name="Число отзывов",
    )

    class Meta:
        verbose_name = "Профиль"
        verbose_name_plural = "Профили"

    def __str__(self):
        return f"Профиль: {self.user.email}"


class FriendRequestDirection(models.TextChoices):
    """Фильтр списка заявок: пришедшие или отправленные."""

    INCOMING = "incoming", "Входящие"
    OUTGOING = "outgoing", "Исходящие"


class FriendRequest(models.Model):
    """Заявка пользователя на добавление в друзья."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Ожидает"
        ACCEPTED = "ACCEPTED", "Принята"
        DECLINED = "DECLINED", "Отклонена"
        CANCELLED = "CANCELLED", "Отменена отправителем"

    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_friend_requests",
        verbose_name="Отправитель",
    )
    to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_friend_requests",
        verbose_name="Получатель",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Статус",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Создана",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Изменена",
    )

    class Meta:
        verbose_name = "Заявка в друзья"
        verbose_name_plural = "Заявки в друзья"
        constraints = [
            models.UniqueConstraint(
                fields=["from_user", "to_user"],
                condition=models.Q(status="PENDING"),
                name="uniq_pending_friend_request_direction",
            ),
            models.CheckConstraint(
                condition=~models.Q(from_user=models.F("to_user")),
                name="friend_request_no_self",
            ),
        ]

    def __str__(self):
        return f"{self.from_user.email} → {self.to_user.email} ({self.status})"


class UserSkill(models.Model):
    """Навык пользователя: что преподаёт (TEACH) или учит (LEARN)."""

    class Type(models.TextChoices):
        TEACH = "TEACH", "Преподаю"
        LEARN = "LEARN", "Учу"

    class Level(models.TextChoices):
        BEGINNER = "BEGINNER", "Начинающий"
        INTERMEDIATE = "INTERMEDIATE", "Средний"
        EXPERT = "EXPERT", "Эксперт"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="skills",
        verbose_name="Пользователь",
    )
    skill = models.ForeignKey(
        "skills.Skill",
        on_delete=models.CASCADE,
        related_name="user_skills",
        verbose_name="Навык",
    )
    type = models.CharField(max_length=5, choices=Type.choices, verbose_name="Тип")
    level = models.CharField(
        max_length=12,
        choices=Level.choices,
        default=Level.INTERMEDIATE,
        verbose_name="Уровень",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Добавлен")

    class Meta:
        verbose_name = "Навык пользователя"
        verbose_name_plural = "Навыки пользователей"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "skill", "type"],
                name="uniq_user_skill_type",
            ),
        ]

    def __str__(self):
        return f"{self.user.email} — {self.get_type_display()} {self.skill.title}"
