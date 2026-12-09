import logging

from django.core.cache import cache
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from notifications.services import detect_new_matches

from .cache_keys import matches_cache_key
from .constants import CACHE_TIMEOUT
from .selectors import get_matches_for_user
from .serializers import MatchSerializer

logger = logging.getLogger(__name__)


class MatchListView(APIView):
    """GET /api/matches/ — мэтчи для текущего юзера (кэш Redis, TTL 15m).

    Кэш: точечный delete при UserSkill; поколение ключа при Review
    (см. MatchesConfig.ready / signals.py).
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Мэтчи текущего пользователя",
        description=(
            "Скоринг: взаимные навыки + буст FRIEND_BOOST для друзей (is_friend=true)."
        ),
        responses=MatchSerializer(many=True),
    )
    def get(self, request):
        user = request.user
        cache_key = matches_cache_key(user.pk)
        matches = cache.get(cache_key)

        if matches is None:
            try:
                matches = get_matches_for_user(user)
                cache.set(cache_key, matches, timeout=CACHE_TIMEOUT)
            except Exception:
                logger.exception("Failed to get matches for user %s", user.pk)
                return Response({"detail": "Internal server error"}, status=500)

        try:
            detect_new_matches(user, matches)
        except Exception:
            logger.exception(
                "Failed to detect new matches for user %s",
                user.pk,
            )

        serializer = MatchSerializer(matches, many=True)
        return Response(serializer.data)
