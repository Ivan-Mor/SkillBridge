from rest_framework.routers import DefaultRouter

from .views import UserProfileViewSet, UserSkillViewSet

router = DefaultRouter()
router.register(r"profiles", UserProfileViewSet, basename="userprofile")
router.register(r"user-skills", UserSkillViewSet, basename="user-skill")

urlpatterns = router.urls
