from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.models import User
from accounts.serializers import (
    ActivateSerializer,
    BlacklistTokenRefreshSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
)
from accounts.services import BlacklistService
from accounts.tasks import send_activation_email, send_password_reset_email
from profiles.serializers import UserProfileSerializer, UserSkillSerializer


class LogoutView(APIView):
    """
    Выход: кладёт access и (если передан) refresh токены в blacklist.

    Access берётся из заголовка Authorization — он уже провалидирован нашим
    JWTAuthentication и доступен как request.auth. Refresh передаёт клиент в
    теле запроса ({"refresh": "<token>"}) — опционально, добавляется
    best-effort: протухший/невалидный refresh не мешает logout.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        BlacklistService.add(str(request.auth))

        refresh = request.data.get("refresh")
        if refresh:
            try:
                BlacklistService.add(refresh)
            except TokenError:
                # Невалидный/протухший refresh
                pass

        return Response(
            {"detail": "Successfully logged out."},
            status=status.HTTP_200_OK,
        )


class MeView(APIView):
    """Возвращает данные текущего авторизованного пользователя."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = (
            User.objects.select_related("profile")
            .prefetch_related("skills__skill")
            .get(pk=request.user.pk)
        )

        return Response(
            {
                "id": user.id,
                "email": user.email,
                "role": user.role,
                "karma_debt": user.karma_debt,
                "learn_unpaid": user.learn_unpaid,
                "profile": UserProfileSerializer(user.profile).data,
                "skills": UserSkillSerializer(
                    user.skills.all(),
                    many=True,
                ).data,
            },
            status=status.HTTP_200_OK,
        )


class PasswordChangeView(APIView):
    """Смена пароля авторизованным пользователем."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        # Отзываем текущий access token.
        BlacklistService.add(str(request.auth))

        # Refresh передаётся клиентом опционально.
        refresh = request.data.get("refresh")
        if refresh:
            try:
                BlacklistService.add(refresh)
            except TokenError:
                # Невалидный/протухший refresh не мешает смене пароля.
                pass

        return Response(
            {"detail": "Пароль успешно изменён."},
            status=status.HTTP_200_OK,
        )


class BlacklistTokenRefreshView(TokenRefreshView):
    """TokenRefreshView с проверкой blacklist'а refresh через сериализатор."""

    serializer_class = BlacklistTokenRefreshSerializer


class LoginView(TokenObtainPairView):
    """Логин со scoped throttle против брутфорса (rate из LOGIN_THROTTLE_RATE)."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class RegisterView(APIView):
    """Регистрация: создаёт неактивный аккаунт (is_active=False)."""

    # Публичный эндпоинт: НЕ запускаем JWTAuthentication. Иначе невалидный/
    # протухший Authorization из чужой сессии режет запрос как 401 ещё до
    # проверки AllowAny. Смотри правило из Task 0 (healthcheck) — то же самое.
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        send_activation_email.delay(user.id)
        return Response(
            {
                "detail": "Аккаунт создан. Проверьте почту для активации.",
                "email": user.email,
            },
            status=status.HTTP_201_CREATED,
        )


class ActivateView(APIView):
    """Активация аккаунта: POST {uid, token} → is_active=True."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ActivateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": "Аккаунт активирован. Можно войти."},
            status=status.HTTP_200_OK,
        )


class PasswordResetRequestView(APIView):
    """Запрос сброса пароля: {email} → письмо со ссылкой (если юзер есть)."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        if user is not None:
            send_password_reset_email.delay(user.id)
        # Всегда 200 — не раскрывать существование email (защита от перебора).
        return Response(
            {"detail": "Если аккаунт с таким email существует, письмо отправлено."},
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    """Подтверждение сброса пароля: POST {uid, token, new_password, new_password2}."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": "Пароль изменён. Можно войти с новым паролем."},
            status=status.HTTP_200_OK,
        )
