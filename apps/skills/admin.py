from django.contrib import admin

from .models import Skill, SkillRequest


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "category",
        "created_at",
    )

    list_filter = ("category",)

    search_fields = (
        "title",
        "description",
    )


@admin.register(SkillRequest)
class SkillRequestAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "user",
        "category",
        "status",
        "reviewed_by",
        "created_at",
    )
    list_filter = ("status", "category")
    search_fields = ("title", "user__email")
    raw_id_fields = ("user", "reviewed_by")
    date_hierarchy = "created_at"
