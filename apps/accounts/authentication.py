from django.utils.translation import gettext_lazy as _
from rest_framework_simplejwt.authentication import (
    JWTAuthentication as SimpleJWTAuthentication,
)
from rest_framework_simplejwt.exceptions import InvalidToken

from accounts.services import BlacklistService


class JWTAuthentication(SimpleJWTAuthentication):
    """
    JWTAuthentication с проверкой blacklist'а в Redis.

    Наследует стандартную логику simplejwt (парсинг заголовка, валидация
    подписи и exp, резолв пользователя) и добавляет проверку: если jti
    access-токена найден в blacklist'е — запрос отклоняется (401).
    """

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
