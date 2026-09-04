from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthCheckView(APIView):
    # Публичный эндпоинт: не гоняем JWT, иначе Authorization с валидным
    # токеном аутентифицирует юзера и LastSeenMiddleware пишет last_seen.
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok"})
