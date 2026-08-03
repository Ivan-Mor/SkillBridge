from django.urls import path
from rest_framework_simplejwt.views import (
    TokenVerifyView,
)

from accounts.views import (
    ActivateView,
    BlacklistTokenRefreshView,
    LoginView,
    LogoutView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RegisterView,
)

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("activate/", ActivateView.as_view(), name="activate"),
    path(
        "password/reset/",
        PasswordResetRequestView.as_view(),
        name="password_reset_request",
    ),
    path(
        "password/reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path("login/", LoginView.as_view(), name=""),
    path("refresh/", BlacklistTokenRefreshView.as_view(), name=""),
    path("verify/", TokenVerifyView.as_view(), name=""),
    path("logout/", LogoutView.as_view(), name="logout"),
]
