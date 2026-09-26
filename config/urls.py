from django.contrib import admin
from django.urls import include, path

from common.views import HealthCheckView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", HealthCheckView.as_view(), name="health-check"),
    path("api/", include("profiles.urls")),
    path("api/", include("skills.urls")),
    path("api/", include("matches.urls")),
    path("api/", include("reviews.urls")),
    path("api/", include("session_logs.urls")),
    path("api/auth/", include("accounts.urls")),
    path("api/", include("certificates.urls")),
]
