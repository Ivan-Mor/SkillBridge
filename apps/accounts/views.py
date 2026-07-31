from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.serializers import BlacklistTokenRefreshSerializer
from accounts.services import BlacklistService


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


class BlacklistTokenRefreshView(TokenRefreshView):
    """TokenRefreshView с проверкой blacklist'а refresh через сериализатор."""

    serializer_class = BlacklistTokenRefreshSerializer


class LoginView(TokenObtainPairView):
    """Логин со scoped throttle против брутфорса (rate из LOGIN_THROTTLE_RATE)."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"
