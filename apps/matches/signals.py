import logging

from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from profiles.models import UserProfile

from .cache_keys import bump_matches_generation, matches_cache_key

logger = logging.getLogger(__name__)


@receiver(post_save, sender="profiles.UserSkill")
@receiver(post_delete, sender="profiles.UserSkill")
def invalidate_matches_cache(instance, **kwargs):
    """Сбросить кэш мэтчей юзера при изменении его UserSkill.

    Signal подключается в MatchesConfig.ready() → работает во всех сценариях:
    request-flow, tests, management commands, migrations.
    """
    cache_key = matches_cache_key(instance.user_id)
    cache.delete(cache_key)
    logger.debug("Invalidated matches cache for user %s", instance.user_id)


@receiver(post_save, sender="reviews.Review")
@receiver(post_delete, sender="reviews.Review")
def bump_matches_generation_on_review(instance, **kwargs):
    """Сменить поколение кэша мэтчей после коммита отзыва.

    avg_rating пересчитывается в reviews.signals в том же post_save/post_delete.
    Бамп только в on_commit: иначе GET может пересчитать score, пока в БД
    ещё старый avg_rating (matches в INSTALLED_APPS раньше reviews).
    """
    transaction.on_commit(bump_matches_generation)


@receiver(m2m_changed, sender=UserProfile.friends.through)
def bump_matches_generation_on_friendship(action, **kwargs):
    """Сменить поколение кэша мэтчей после изменения дружбы.

    FRIEND_BOOST влияет на порядок мэтчей, поэтому любое изменение
    UserProfile.friends (accept/auto-accept/unfriend) обязано сбрасывать
    кэш. Бамп поколения (как для Review), после коммита транзакции.
    """
    if action not in ("post_add", "post_remove", "post_clear"):
        return
    transaction.on_commit(bump_matches_generation)
