from django.contrib import admin

from .models import Category, Skill, SkillRequest


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("slug", "title")
    search_fields = ("slug", "title")


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "get_categories",
        "created_at",
    )

    list_filter = ("categories",)

    search_fields = (
        "title",
        "description",
    )

    filter_horizontal = ("categories",)

    @admin.display(description="Категории")
    def get_categories(self, obj):
        return ", ".join(category.slug for category in obj.categories.all())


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
