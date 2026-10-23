from django.contrib import admin
from django.utils import timezone

from .models import Certificate


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "skill",
        "is_verified",
        "verified_by",
        "created_at",
    )

    list_filter = (
        "is_verified",
        "skill__categories",
    )

    search_fields = (
        "user__email",
        "skill__title",
    )

    raw_id_fields = (
        "user",
        "skill",
        "verified_by",
    )

    date_hierarchy = "created_at"

    actions = (
        "verify_selected",
        "unverify_selected",
    )

    @admin.action(description="Подтвердить выбранные сертификаты")
    def verify_selected(self, request, queryset):
        queryset.update(
            is_verified=True,
            verified_by=request.user,
            verified_at=timezone.now(),
        )

    @admin.action(description="Снять подтверждение")
    def unverify_selected(self, request, queryset):
        queryset.update(
            is_verified=False,
            verified_by=None,
            verified_at=None,
        )
