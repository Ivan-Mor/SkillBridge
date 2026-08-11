import logging

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .constants import CACHE_KEY_TEMPLATE

logger = logging.getLogger(__name__)


@receiver(post_save, sender="profiles.UserSkill")
@receiver(post_delete, sender="profiles.UserSkill")
def invalidate_matches_cache(instance, **kwargs):
    """Сбросить кэш мэтчей юзера при изменении его UserSkill.

    Signal подключается в MatchesConfig.ready() → работает во всех сценариях:
    request-flow, tests, management commands, migrations.
    """
    cache_key = CACHE_KEY_TEMPLATE.format(user_id=instance.user_id)
    cache.delete(cache_key)
    logger.debug("Invalidated matches cache for user %s", instance.user_id)
