import logging

from django.core.cache import cache
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .constants import CACHE_KEY_TEMPLATE, CACHE_TIMEOUT
from .selectors import get_matches_for_user
from .serializers import MatchSerializer

logger = logging.getLogger(__name__)


class MatchListView(APIView):
    """GET /api/matches/ — мэтчи для текущего юзера (кэш Redis, TTL 15m).

    Кэш инвалидируется signals.py при изменении UserSkill (см. MatchesConfig.ready).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        cache_key = CACHE_KEY_TEMPLATE.format(user_id=user.pk)
        matches = cache.get(cache_key)

        if matches is None:
            try:
                matches = get_matches_for_user(user)
                cache.set(cache_key, matches, timeout=CACHE_TIMEOUT)
            except Exception:
                # DRF и так отдаст 500, но логируем явно для observability.
                logger.exception("Failed to get matches for user %s", user.pk)
                return Response({"detail": "Internal server error"}, status=500)

        serializer = MatchSerializer(matches, many=True)
        return Response(serializer.data)
