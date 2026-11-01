from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.github.views import GitHubOAuth2Adapter
from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from dj_rest_auth.registration.views import SocialLoginView
from django.conf import settings
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenVerifyView,
)

from accounts.models import User
from accounts.serializers import (
    ActivateSerializer,
    BlacklistTokenRefreshSerializer,
    LoginSerializer,
    MeSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
)
from accounts.services import BlacklistService, TelegramAuthService
from accounts.tasks import send_activation_email, send_password_reset_email
from common.serializers import DetailSerializer
from profiles.serializers import UserProfileSerializer, UserSkillSerializer


class LogoutView(APIView):
    """
    Выход: access (из request.auth) и опциональный refresh из тела
    ({"refresh": "<token>"}) кладутся в Redis-blacklist.
    Refresh — best-effort: протухший/невалидный не мешает logout.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=inline_serializer(
            name="LogoutRequest",
            fields={"refresh": serializers.CharField(required=False)},
        ),
        responses={200: DetailSerializer},
    )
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

    @extend_schema(responses=MeSerializer)
    def get(self, request):
        user = (
            User.objects.select_related("profile")
            .prefetch_related("skills__skill__categories")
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

    @extend_schema(
        request=PasswordChangeSerializer,
        responses={200: DetailSerializer},
    )
    def post(self, request):
        serializer = PasswordChangeSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        BlacklistService.add(str(request.auth))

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
    """
    TokenRefreshView с проверкой blacklist'а refresh через сериализатор.

    auth=[] для схемы: эндпоинт публичный — Authorization-заголовок не нужен,
    иначе в Swagger у него появляется замок jwtAuth.
    """

    serializer_class = BlacklistTokenRefreshSerializer

    @extend_schema(auth=[])
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class VerifyTokenView(TokenVerifyView):
    """Публичная проверка токена (см. auth=[] у BlacklistTokenRefreshView)."""

    @extend_schema(auth=[])
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class LoginView(TokenObtainPairView):
    """
    Логин со scoped throttle против брутфорса (rate из LOGIN_THROTTLE_RATE)
    и отказом заблокированным юзерам (403, см. LoginSerializer).
    """

    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class RegisterView(APIView):
    """Регистрация: создаёт неактивный аккаунт (is_active=False)."""

    # authentication_classes=[]: иначе невалидный/протухший Authorization
    # из чужой сессии даёт 401 до проверки AllowAny.
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    @extend_schema(
        auth=[],
        request=RegisterSerializer,
        responses={
            201: inline_serializer(
                name="RegisterResponse",
                fields={
                    "detail": serializers.CharField(read_only=True),
                    "email": serializers.EmailField(read_only=True),
                },
            ),
        },
    )
    def post(self, request):
        serializer = RegisterSerializer(
            data=request.data,
            context={"request": request},
        )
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

    @extend_schema(
        auth=[],
        request=ActivateSerializer,
        responses={200: DetailSerializer},
    )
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

    @extend_schema(
        auth=[],
        request=PasswordResetRequestSerializer,
        responses={200: DetailSerializer},
    )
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

    @extend_schema(
        auth=[],
        request=PasswordResetConfirmSerializer,
        responses={200: DetailSerializer},
    )
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": "Пароль изменён. Можно войти с новым паролем."},
            status=status.HTTP_200_OK,
        )


class GoogleLoginView(SocialLoginView):
    """POST {code} — обмен кода Google на наши SimpleJWT."""

    adapter_class = GoogleOAuth2Adapter
    client_class = OAuth2Client
    callback_url = f"{settings.FRONTEND_URL}/auth/google/callback"
    # Публичный эндпоинт, см. RegisterView; throttle как у парольного логина.
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class GitHubLoginView(SocialLoginView):
    """POST {code} — обмен кода GitHub на наши SimpleJWT."""

    adapter_class = GitHubOAuth2Adapter
    client_class = OAuth2Client
    callback_url = f"{settings.FRONTEND_URL}/auth/github/callback"
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class TelegramLinkView(APIView):
    """Привязывает Telegram Login Widget к текущему аккаунту."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=inline_serializer(
            name="TelegramLinkRequest",
            fields={
                "id": serializers.IntegerField(),
                "first_name": serializers.CharField(required=False),
                "last_name": serializers.CharField(required=False),
                "username": serializers.CharField(required=False),
                "photo_url": serializers.URLField(required=False),
                "auth_date": serializers.IntegerField(),
                "hash": serializers.CharField(),
            },
        ),
        responses={
            200: DetailSerializer,
            400: DetailSerializer,
            403: DetailSerializer,
            409: DetailSerializer,
        },
    )
    def post(self, request):
        if not settings.TELEGRAM_LOGIN_ENABLED:
            return Response(
                {"detail": "Telegram login отключён."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if request.user.is_blocked:
            return Response(
                {"detail": "Аккаунт заблокирован."},
                status=status.HTTP_403_FORBIDDEN,
            )

        telegram_data = request.data

        try:
            is_valid = TelegramAuthService.verify(telegram_data)
        except TimeoutError:
            is_valid = False

        if not is_valid:
            return Response(
                {"detail": "Некорректные или просроченные данные Telegram."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        telegram_id = str(telegram_data["id"])
        extra_data = {
            key: telegram_data[key]
            for key in (
                "id",
                "first_name",
                "last_name",
                "username",
                "photo_url",
                "auth_date",
            )
            if key in telegram_data
        }

        account, created = SocialAccount.objects.get_or_create(
            provider="telegram",
            uid=telegram_id,
            defaults={
                "user": request.user,
                "extra_data": extra_data,
            },
        )

        if not created and account.user_id != request.user.id:
            return Response(
                {"detail": "Этот Telegram уже привязан к другому аккаунту."},
                status=status.HTTP_409_CONFLICT,
            )

        if not created:
            account.extra_data = extra_data
            account.save(update_fields=["extra_data"])

        return Response(
            {"detail": "Telegram успешно привязан."},
            status=status.HTTP_200_OK,
        )


class TelegramLoginView(APIView):
    """Вход через ранее привязанный Telegram."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        auth=[],
        request=inline_serializer(
            name="TelegramLoginRequest",
            fields={
                "id": serializers.IntegerField(),
                "first_name": serializers.CharField(required=False),
                "last_name": serializers.CharField(required=False),
                "username": serializers.CharField(required=False),
                "photo_url": serializers.URLField(required=False),
                "auth_date": serializers.IntegerField(),
                "hash": serializers.CharField(),
            },
        ),
        responses={
            200: inline_serializer(
                name="TelegramLoginResponse",
                fields={
                    "access": serializers.CharField(),
                    "refresh": serializers.CharField(),
                },
            ),
            400: DetailSerializer,
            401: DetailSerializer,
            403: DetailSerializer,
        },
    )
    def post(self, request):
        if not settings.TELEGRAM_LOGIN_ENABLED:
            return Response(
                {"detail": "Telegram login отключён."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            is_valid = TelegramAuthService.verify(request.data)
        except TimeoutError:
            is_valid = False

        if not is_valid:
            return Response(
                {"detail": "Некорректные или просроченные данные Telegram."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        telegram_id = str(request.data["id"])

        account = (
            SocialAccount.objects.select_related("user")
            .filter(provider="telegram", uid=telegram_id)
            .first()
        )

        if account is None:
            return Response(
                {"detail": "Telegram не привязан к аккаунту."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        user = account.user

        if user.is_blocked:
            return Response(
                {"detail": "Аккаунт заблокирован."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not user.is_active:
            return Response(
                {"detail": "Аккаунт не активирован."},
                status=status.HTTP_403_FORBIDDEN,
            )

        refresh = RefreshToken.for_user(user)

        return Response(
            {
                "refresh": str(refresh),
                "access": str(refresh.access_token),
            },
            status=status.HTTP_200_OK,
        )
