from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import SkillRequestViewSet, SkillViewSet

router = DefaultRouter()
router.register("skills", SkillViewSet, basename="skill")

skill_request_router = DefaultRouter()
skill_request_router.register(
    "skill-requests",
    SkillRequestViewSet,
    basename="skill-request",
)

urlpatterns = [
    path("", include(router.urls)),
    path("", include(skill_request_router.urls)),
]
