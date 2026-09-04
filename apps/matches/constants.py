"""Общие константы модуля matches (используются в views и signals)."""

CACHE_KEY_TEMPLATE = "matches:v1:g{gen}:user:{user_id}"
CACHE_TIMEOUT = 60 * 15  # 15 минут (по ТЗ)
# Поколение кэша: без TTL, иначе после простоя старые ключи вдруг станут «свежими».
MATCHES_GEN_KEY = "matches:v1:gen"
