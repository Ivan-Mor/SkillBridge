import time

from django.core.cache import cache
from rest_framework_simplejwt.tokens import UntypedToken

BLACKLIST_PREFIX = "jwt:blacklist"


class BlacklistService:
    """
    Управляет blacklist'ом JWT в Redis.

    JWT самодостаточен (подписан SECRET_KEY, валиден до exp) — отозвать его
    нельзя. Поэтому при logout кладём jti токена в Redis с TTL = оставшаяся
    жизнь токена. Кастомный authentication backend при каждом запросе
    проверяет jti access-токена по этому blacklist'у → мгновенный logout.
    """

    @staticmethod
    def _key(jti: str) -> str:
        return f"{BLACKLIST_PREFIX}:{jti}"

    @staticmethod
    def add(token: str) -> None:
        """
        Добавить токен (access или refresh) в blacklist.

        Принимает любой валидный токен simplejwt — неважно, access это или
        refresh: важен только jti и оставшийся срок жизни.

        Raises:
            TokenError: токен невалиден, подделан или протух.
        """
        # UntypedToken валидирует подпись и клэймы (exp, jti), но НЕ проверяет
        # token_type — принимает и access, и refresh. Базовый Token не годится:
        # у него token_type=None и __init__ бросает TokenError.
        decoded = UntypedToken(token)
        jti = decoded["jti"]
        ttl = decoded["exp"] - int(time.time())

        if ttl <= 0:
            return

        cache.set(BlacklistService._key(jti), True, timeout=ttl)

    @staticmethod
    def contains(jti: str) -> bool:
        """В blacklist ли jti."""
        return cache.get(BlacklistService._key(jti)) is not None
