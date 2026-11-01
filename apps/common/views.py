from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import HealthSerializer


class HealthCheckView(APIView):
    # Публичный эндпоинт: не гоняем JWT, иначе Authorization с валидным
    # токеном аутентифицирует юзера и LastSeenMiddleware пишет last_seen.
    authentication_classes: list = []
    permission_classes = [AllowAny]
    # Без этого LB/k8s-проба с одного IP исчерпает anon-throttle (100/day)
    # и оркестратор посчитает сервис мёртвым.
    throttle_classes: list = []

    @extend_schema(auth=[], responses=HealthSerializer)
    def get(self, request):
        return Response({"status": "ok"})
