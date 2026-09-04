"""Ключи кэша выдачи мэтчей и поколение инвалидации."""

from django.core.cache import cache

from .constants import CACHE_KEY_TEMPLATE, MATCHES_GEN_KEY


def get_matches_generation():
    """Текущее поколение кэша. Нет ключа → 0.

    int(): часть бэкендов отдаёт INCR строкой, иначе ключ будет g'1' / gNone.
    """
    gen = cache.get(MATCHES_GEN_KEY)
    if gen is None:
        return 0
    return int(gen)


def matches_cache_key(user_id):
    return CACHE_KEY_TEMPLATE.format(gen=get_matches_generation(), user_id=user_id)


def bump_matches_generation():
    """Атомарно поднять поколение. Ключ без TTL (timeout=None).

    cache.incr() бросает ValueError, если ключа ещё нет (первый запуск,
    рестарт Redis). cache.add атомарно ставит 1, если ключа не было;
    иначе incr.
    """
    if not cache.add(MATCHES_GEN_KEY, 1, timeout=None):
        cache.incr(MATCHES_GEN_KEY)
