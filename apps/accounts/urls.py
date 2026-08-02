from django.urls import path
from rest_framework_simplejwt.views import (
    TokenVerifyView,
)

from accounts.views import (
    ActivateView,
    BlacklistTokenRefreshView,
    LoginView,
    LogoutView,
    RegisterView,
)

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("activate/", ActivateView.as_view(), name="activate"),
    path("login/", LoginView.as_view(), name=""),
    path("refresh/", BlacklistTokenRefreshView.as_view(), name=""),
    path("verify/", TokenVerifyView.as_view(), name=""),
    path("logout/", LogoutView.as_view(), name="logout"),
]
