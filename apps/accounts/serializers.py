from django.utils.translation import gettext_lazy as _
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.services import BlacklistService


class BlacklistTokenRefreshSerializer(TokenRefreshSerializer):
    """
    TokenRefreshSerializer с проверкой blacklist'а refresh-токена.

    TokenRefreshView публичный (AllowAny) и валидирует refresh сам — в обход
    DEFAULT_AUTHENTICATION_CLASSES. Поэтому наш JWTAuthentication с проверкой
    blacklist туда не доходит: после logout refresh всё ещё мог выдавать новые
    access. Этот сериализатор закрывает дыру: если jti refresh'а найден в
    blacklist — выдача нового access блокируется (401 InvalidToken).
    """

    def validate(self, attrs):
        # Проверяем blacklist ДО super(): иначе super() успеет сгенерировать
        # новый access. Парсим refresh здесь ради jti — сигнатуру/ exp super()
        # перепроверит ещё раз, это безопасно.
        try:
            refresh = RefreshToken(attrs["refresh"])
        except TokenError as exc:
            raise InvalidToken(
                {
                    "detail": _("Token is invalid or expired"),
                    "messages": [
                        {
                            "token_class": "RefreshToken",
                            "token_type": "refresh",
                            "message": str(exc),
                        }
                    ],
                }
            ) from exc

        if BlacklistService.contains(refresh["jti"]):
            raise InvalidToken(
                {
                    "detail": _("Refresh token has been blacklisted."),
                    "messages": [
                        {
                            "token_class": "RefreshToken",
                            "token_type": "refresh",
                            "message": "Refresh token has been blacklisted.",
                        }
                    ],
                }
            )

        return super().validate(attrs)
