from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from common.views import HealthCheckView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", HealthCheckView.as_view(), name="health-check"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/schema/swagger-ui/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path(
        "api/schema/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
    path("api/", include("profiles.urls")),
    path("api/", include("skills.urls")),
    path("api/", include("matches.urls")),
    path("api/", include("reviews.urls")),
    path("api/", include("session_logs.urls")),
    path("api/auth/", include("accounts.urls")),
    path("api/", include("certificates.urls")),
    path("api/", include("notifications.urls")),
]
