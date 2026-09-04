from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class Skill(models.Model):
    class Category(models.TextChoices):
        PROGRAMMING = "PROGRAMMING", "Programming"
        LANGUAGES = "LANGUAGES", "Languages"
        DESIGN = "DESIGN", "Design"
        MUSIC = "MUSIC", "Music"
        BUSINESS = "BUSINESS", "Business"
        FITNESS = "FITNESS", "Fitness"
        COOKING = "COOKING", "Cooking"
        OTHER = "OTHER", "Other"

    title = models.CharField(max_length=100, unique=True)
    category = models.CharField(
        max_length=50,
        choices=Category.choices,
        default=Category.OTHER,
    )
    description = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]
        indexes = [
            models.Index(fields=["category"]),
        ]

    def __str__(self):
        return self.title


class SkillRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="skill_requests",
        verbose_name="Пользователь",
    )
    title = models.CharField(max_length=100, verbose_name="Название")
    category = models.CharField(
        max_length=50,
        choices=Skill.Category.choices,
        default=Skill.Category.OTHER,
        verbose_name="Категория",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Статус",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_skill_requests",
        verbose_name="Проверил",
    )
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Дата проверки",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлён")

    class Meta:
        verbose_name = "Заявка на навык"
        verbose_name_plural = "Заявки на навыки"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                Lower("title"),
                "user",
                condition=models.Q(status="PENDING"),
                name="uniq_pending_skillrequest_user_title",
            ),
        ]

    def __str__(self):
        return f"{self.user.email} — {self.title} ({self.status})"
