from django.contrib import admin

from .models import UserProfile, UserSkill


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "country",
        "avg_rating",
        "reviews_count",
        "bio_short",
        "has_avatar",
    )
    list_filter = ("country",)
    search_fields = ("user__email", "bio")
    raw_id_fields = ("user", "friends")

    def bio_short(self, obj):
        return obj.bio[:50] + "..." if len(obj.bio) > 50 else obj.bio

    bio_short.short_description = "Bio"

    def has_avatar(self, obj):
        return bool(obj.avatar)

    has_avatar.boolean = True
    has_avatar.short_description = "Аватар"


@admin.register(UserSkill)
class UserSkillAdmin(admin.ModelAdmin):
    list_display = ("user", "skill", "type", "level", "created_at")
    list_filter = ("type", "level", "skill__categories")
    search_fields = ("user__email", "skill__title")
    raw_id_fields = ("user", "skill")
