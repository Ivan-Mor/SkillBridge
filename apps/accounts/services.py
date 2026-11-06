import hashlib
import hmac
import http.client
import json
import logging
import time
from urllib import request
from urllib.parse import urlencode

from django.conf import settings
from django.core.cache import cache
from rest_framework_simplejwt.tokens import UntypedToken

BLACKLIST_PREFIX = "jwt:blacklist"
logger = logging.getLogger(__name__)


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


class CaptchaService:
    """Проверяет токен Yandex SmartCaptcha через серверный API."""

    VERIFY_URL = "https://smartcaptcha.cloud.yandex.ru/validate"
    TIMEOUT = 2

    @staticmethod
    def verify(token: str, ip: str | None = None) -> bool:
        """
        Проверяет CAPTCHA-токен на стороне Yandex.

        Возвращает True только если Yandex подтвердил токен.
        При ошибке сети/API возвращает False.
        """
        if not settings.CAPTCHA_ENABLED:
            return True

        if not settings.CAPTCHA_SECRET_KEY:
            logger.error(
                "SmartCaptcha verification is enabled, but the secret key is empty"
            )
            return False

        params = {
            "secret": settings.CAPTCHA_SECRET_KEY,
            "token": token,
        }
        if ip:
            params["ip"] = ip

        payload = urlencode(params).encode("utf-8")
        req = request.Request(
            CaptchaService.VERIFY_URL,
            data=payload,
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=CaptchaService.TIMEOUT) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (
            OSError,
            http.client.HTTPException,
            UnicodeDecodeError,
            json.JSONDecodeError,
        ):
            logger.exception("SmartCaptcha verify failed")
            return False

        return isinstance(data, dict) and data.get("status") == "ok"


class TelegramAuthService:
    """Проверяет подлинность данных Telegram Login Widget."""

    MAX_AUTH_AGE = 300

    @staticmethod
    def verify(data: dict) -> bool:
        if not settings.TELEGRAM_LOGIN_ENABLED:
            return False

        bot_token = settings.TELEGRAM_BOT_TOKEN
        if not bot_token or not isinstance(data, dict):
            return False

        try:
            received_hash = data.get("hash")
            telegram_id = data.get("id")
            auth_date = int(data["auth_date"])

            if (
                not isinstance(received_hash, str)
                or not received_hash
                or not str(telegram_id).isdigit()
            ):
                return False

            current_time = int(time.time())
            if not 0 <= current_time - auth_date <= TelegramAuthService.MAX_AUTH_AGE:
                return False

            check_data = {key: value for key, value in data.items() if key != "hash"}
            if not all(
                isinstance(value, (str, int, float)) for value in check_data.values()
            ):
                return False

            data_check_string = "\n".join(
                f"{key}={value}" for key, value in sorted(check_data.items())
            )

            secret_key = hashlib.sha256(bot_token.encode("utf-8")).digest()
            expected_hash = hmac.new(
                secret_key,
                data_check_string.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()

            return hmac.compare_digest(received_hash, expected_hash)

        except (KeyError, TypeError, ValueError, OverflowError):
            return False
