import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _isolate_cache():
    """Сбрасывать cache до и после каждого теста.

    Изоляция: blacklist (jwt:blacklist:*) и счётчики scoped throttles
    (login/register/password_reset) не должны утекать между тестами —
    иначе throttle накопит счётчик и завалит тесты в CI (один IP runner'а).
    """
    cache.clear()
    yield
    cache.clear()
