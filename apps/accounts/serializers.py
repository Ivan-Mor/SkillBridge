from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.services import BlacklistService, CaptchaService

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
    captcha_token = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ("email", "password", "password2", "captcha_token")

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

        if settings.CAPTCHA_ENABLED:
            captcha_token = attrs.get("captcha_token")

            if not captcha_token:
                raise serializers.ValidationError(
                    {"captcha_token": "CAPTCHA обязательна."}
                )

            if not CaptchaService.verify(captcha_token):
                raise serializers.ValidationError(
                    {"captcha_token": "Невалидная CAPTCHA."}
                )

        return attrs

    def create(self, validated_data):
        validated_data.pop("password2")  # поле только для валидации
        validated_data.pop("captcha_token", None)

        return User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            is_active=False,  # активация по ссылке из письма (1.4.5/1.4.6)
        )


class ActivateSerializer(serializers.Serializer):
    """Активация аккаунта по uid + token (из ссылки в письме)."""

    uid = serializers.CharField()
    token = serializers.CharField()

    def validate(self, attrs):
        # Декодим uid (base64) → pk → user. Любая ошибка → невалидный uid.
        try:
            uid_decoded = force_str(urlsafe_base64_decode(attrs["uid"]))
            user = User.objects.get(pk=uid_decoded)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist) as exc:
            raise serializers.ValidationError({"uid": "Невалидный uid."}) from exc

        if user.is_active:
            raise serializers.ValidationError({"uid": "Аккаунт уже активирован."})

        if not default_token_generator.check_token(user, attrs["token"]):
            raise serializers.ValidationError(
                {"token": "Невалидный или истекший токен."}
            )

        attrs["user"] = user  # для save() — не декодить повторно
        return attrs

    def save(self):
        user = self.validated_data["user"]
        user.is_active = True
        user.save(update_fields=["is_active"])


class PasswordResetRequestSerializer(serializers.Serializer):
    """Запрос сброса пароля: {email}. Нe падает, если email не существует."""

    email = serializers.EmailField()

    def validate(self, attrs):
        # Не раскрывать существование email: просто кладём user (или None).
        attrs["user"] = User.objects.filter(email__iexact=attrs["email"]).first()
        return attrs


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Подтверждение сброса: {uid, token, new_password, new_password2}."""

    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True)
    new_password2 = serializers.CharField(write_only=True)

    def validate(self, attrs):
        # Декодим uid → user.
        try:
            uid_decoded = force_str(urlsafe_base64_decode(attrs["uid"]))
            user = User.objects.get(pk=uid_decoded)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist) as exc:
            raise serializers.ValidationError({"uid": "Невалидный uid."}) from exc

        # check_token: False если токен протух/подделан ИЛИ пароль уже сменён
        # (PasswordResetTokenGenerator привязан к password — одноразовость бесплатна,
        # в отличие от ActivateSerializer, где нужно было явно проверять is_active).
        if not default_token_generator.check_token(user, attrs["token"]):
            raise serializers.ValidationError(
                {"token": "Невалидный или истекший токен."}
            )

        if attrs["new_password"] != attrs["new_password2"]:
            raise serializers.ValidationError({"new_password2": "Пароли не совпадают."})

        # Сложность пароля через AUTH_PASSWORD_VALIDATORS. Здесь передаём user:
        # UserAttributeSimilarityValidator сработает (пароль ≠ email).
        try:
            validate_password(attrs["new_password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {"new_password": list(exc.messages)}
            ) from exc

        attrs["user"] = user
        return attrs

    def save(self):
        user = self.validated_data["user"]
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])


class PasswordChangeSerializer(serializers.Serializer):
    """Смена пароля авторизованным пользователем."""

    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)
    new_password2 = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = self.context["request"].user

        if not user.check_password(attrs["old_password"]):
            raise serializers.ValidationError(
                {"old_password": "Неверный текущий пароль."}
            )

        if attrs["new_password"] != attrs["new_password2"]:
            raise serializers.ValidationError({"new_password2": "Пароли не совпадают."})

        try:
            validate_password(attrs["new_password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {"new_password": list(exc.messages)}
            ) from exc

        return attrs

    def save(self):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])
        return user
