# views.py
import logging
from django.core.cache import cache
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .selectors import get_matches_for_user
from .serializers import MatchSerializer

logger = logging.getLogger(__name__)

CACHE_KEY_TEMPLATE = "matches:v1:user:{user_id}"
CACHE_TIMEOUT = 60 * 15  # 15 минут


class MatchListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        cache_key = CACHE_KEY_TEMPLATE.format(user_id=user.pk)
        matches = cache.get(cache_key)

        if matches is None:
            try:
                matches = get_matches_for_user(user)
                cache.set(cache_key, matches, timeout=CACHE_TIMEOUT)
            except Exception as e:
                logger.exception("Failed to get matches for user %s", user.pk)
                return Response(
                    {"detail": "Internal server error"},
                    status=500
                )

        serializer = MatchSerializer(matches, many=True)
        return Response(serializer.data)


# Инвалидация кэша при изменении навыков пользователя
@receiver(post_save, sender='profiles.UserSkill')
@receiver(post_delete, sender='profiles.UserSkill')
def invalidate_matches_cache(instance, **kwargs):
    user_id = instance.user_id
    cache_key = CACHE_KEY_TEMPLATE.format(user_id=user_id)
    cache.delete(cache_key)
    logger.debug("Invalidated matches cache for user %s", user_id)