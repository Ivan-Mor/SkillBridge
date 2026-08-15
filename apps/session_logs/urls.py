from rest_framework.routers import DefaultRouter

from .views import SessionLogViewSet

router = DefaultRouter()
router.register(r"session-logs", SessionLogViewSet, basename="session-log")

urlpatterns = router.urls
