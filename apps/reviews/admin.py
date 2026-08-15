from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("from_user", "to_user", "session", "rating", "created_at")
    list_filter = ("rating",)
    search_fields = ("from_user__email", "to_user__email", "comment")
    raw_id_fields = ("from_user", "to_user", "session")
    date_hierarchy = "created_at"
