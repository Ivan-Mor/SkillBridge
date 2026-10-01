import json
import time
from urllib import error, request

from django.conf import settings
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


class CaptchaService:
    """Проверяет токен Yandex SmartCaptcha через серверный API."""

    VERIFY_URL = "https://smartcaptcha.cloud.yandex.ru/validate"

    @staticmethod
    def verify(token: str) -> bool:
        """
        Проверяет CAPTCHA-токен на стороне Yandex.

        Возвращает True только если Yandex подтвердил токен.
        Ошибка сети/API считается неуспешной проверкой.
        """
        if not settings.CAPTCHA_ENABLED:
            return True

        if not settings.CAPTCHA_SECRET_KEY:
            return False

        payload = json.dumps(
            {
                "secret": settings.CAPTCHA_SECRET_KEY,
                "token": token,
            }
        ).encode("utf-8")

        req = request.Request(
            CaptchaService.VERIFY_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=5) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (error.URLError, error.HTTPError, TimeoutError, json.JSONDecodeError):
            return False

        return bool(data.get("status") == "ok")
