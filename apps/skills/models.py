from django.db import models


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
