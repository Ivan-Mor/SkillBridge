import pytest
from channels.db import database_sync_to_async
from django.db import connections


@pytest.fixture(autouse=True)
async def _close_db_connections():
    """Закрыть Postgres в thread-sensitive пуле asgiref, не в тестовом потоке."""
    yield
    await database_sync_to_async(connections.close_all)()
