from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.services import BlacklistService

User = get_user_model()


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


class RegisterSerializer(serializers.ModelSerializer):
    """Регистрация: email + password + password2. Создаёт User с is_active=False."""

    password = serializers.CharField(write_only=True, required=True)
    password2 = serializers.CharField(write_only=True, required=True)

    class Meta:
        model = User
        fields = ("email", "password", "password2")

    def validate_email(self, value):
        # Case-insensitive проверка уникальности (модельная unique — case-sensitive).
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "Пользователь с таким email уже существует."
            )
        return value

    def validate_password(self, value):
        # Сложность пароля через AUTH_PASSWORD_VALIDATORS из settings.
        # validate_password(value, user=None): UserAttributeSimilarity без user
        # пропускается, остальные валидаторы (MinimumLength/Common/Numeric) срабатывают.
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["password2"]:
            raise serializers.ValidationError({"password2": "Пароли не совпадают."})
        return attrs

    def create(self, validated_data):
        validated_data.pop("password2")  # поле только для валидации
        return User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            is_active=False,  # активация по ссылке из письма (1.4.5/1.4.6)
        )
