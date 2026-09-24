import time

from django.core.cache import cache
from rest_framework_simplejwt.tokens import UntypedToken

BLACKLIST_PREFIX = "jwt:blacklist"


class BlacklistService:
    """
    Blacklist JWT в Redis.

    JWT самодостаточен (подписан, валиден до exp) и отозвать его нельзя,
    поэтому при logout кладём jti в Redis с TTL = остаток жизни токена.
    JWTAuthentication проверяет jti каждого запроса по этому списку.
    """

    @staticmethod
    def _key(jti: str) -> str:
        return f"{BLACKLIST_PREFIX}:{jti}"

    @staticmethod
    def add(token: str) -> None:
        """
        Добавить access или refresh в blacklist (TTL = остаток жизни токена).

        Raises:
            TokenError: токен невалиден, подделан или протух.
        """
        # UntypedToken валидирует подпись и клэймы (exp, jti), но не token_type —
        # принимает и access, и refresh (базовый Token бросил бы TokenError).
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
