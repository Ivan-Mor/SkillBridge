from django.urls import path

from accounts.views import (
    ActivateView,
    BlacklistTokenRefreshView,
    GitHubLoginView,
    GoogleLoginView,
    LoginView,
    LogoutView,
    MeView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RegisterView,
    TelegramLinkView,
    TelegramLoginView,
    VerifyTokenView,
)

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("activate/", ActivateView.as_view(), name="activate"),
    path("google/", GoogleLoginView.as_view(), name="google_login"),
    path("github/", GitHubLoginView.as_view(), name="github_login"),
    path("telegram/link/", TelegramLinkView.as_view(), name="telegram_link"),
    path("telegram/", TelegramLoginView.as_view(), name="telegram_login"),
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
    path(
        "password/change/",
        PasswordChangeView.as_view(),
        name="password_change",
    ),
    path("login/", LoginView.as_view(), name="token_obtain_pair"),
    path("refresh/", BlacklistTokenRefreshView.as_view(), name="token_refresh"),
    path("verify/", VerifyTokenView.as_view(), name="token_verify"),
    path("me/", MeView.as_view(), name="me"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
