"""Общие константы модуля matches (используются в views и signals)."""

CACHE_KEY_TEMPLATE = "matches:v1:user:{user_id}"
CACHE_TIMEOUT = 60 * 15  # 15 минут (по ТЗ)
