from django.urls import path
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenVerifyView,
)

from accounts.views import BlacklistTokenRefreshView, LogoutView

urlpatterns = [
    path("login/", TokenObtainPairView.as_view(), name=""),
    path("refresh/", BlacklistTokenRefreshView.as_view(), name=""),
    path("verify/", TokenVerifyView.as_view(), name=""),
    path("logout/", LogoutView.as_view(), name="logout"),
]
