from django.contrib import admin

from .models import ChatMessage, SessionLog


@admin.register(SessionLog)
class SessionLogAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "mentor",
        "student",
        "skill",
        "status",
        "mentor_confirmed",
        "student_confirmed",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = ("mentor__email", "student__email", "skill__title")
    raw_id_fields = ("mentor", "student", "skill", "offered_by")
    date_hierarchy = "created_at"


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("session", "from_user", "created_at")
    raw_id_fields = ("session", "from_user")
