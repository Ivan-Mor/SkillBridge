from rest_framework.routers import DefaultRouter

from .views import (
    FriendRequestViewSet,
    FriendViewSet,
    UserProfileViewSet,
    UserSkillViewSet,
)

router = DefaultRouter()

router.register(r"profiles", UserProfileViewSet, basename="userprofile")
router.register(r"user-skills", UserSkillViewSet, basename="user-skill")
router.register(
    r"friends/requests",
    FriendRequestViewSet,
    basename="friend-request",
)
router.register(r"friends", FriendViewSet, basename="friend")

urlpatterns = router.urls
