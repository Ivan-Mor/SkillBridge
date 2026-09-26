from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import (
    JWTAuthentication as SimpleJWTAuthentication,
)
from rest_framework_simplejwt.exceptions import InvalidToken

from accounts.services import BlacklistService


class JWTAuthentication(SimpleJWTAuthentication):
    """
    SimpleJWT-аутентификация + проверка jti по Redis-blacklist:
    отозванный (logout, смена пароля) access-токен даёт 401.
    Заблокированный (is_blocked) юзер отсекается здесь же — раньше,
    чем догорит TTL его access-токена.
    """

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if user.is_blocked:
            raise AuthenticationFailed("Аккаунт заблокирован.", code="user_blocked")
        return user

    def get_validated_token(self, raw_token):
        validated_token = super().get_validated_token(raw_token)
        if BlacklistService.contains(validated_token["jti"]):
            raise InvalidToken(
                {
                    "detail": _("Token has been blacklisted."),
                    "messages": [
                        {
                            "token_class": "AccessToken",
                            "token_type": "access",
                            "message": "Token has been blacklisted.",
                        }
                    ],
                }
            )
        return validated_token
