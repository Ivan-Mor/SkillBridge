import pytest
from asgiref.sync import sync_to_async
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connections
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from accounts.services import BlacklistService
from signaling.middleware import WS_CLOSE_UNAUTHORIZED, JwtAuthMiddleware

User = get_user_model()
PASS = "Pass1234!"


@pytest.fixture(autouse=True)
def _isolate_cache():
    cache.clear()
    yield
    cache.clear()


def _authed_app(seen):
    async def accept_app(scope, receive, send):
        seen["scope"] = scope
        while True:
            event = await receive()
            if event["type"] == "websocket.connect":
                await send({"type": "websocket.accept"})
            elif event["type"] == "websocket.disconnect":
                return

    return JwtAuthMiddleware(accept_app)


@database_sync_to_async
def _create_user(**kwargs):
    # UserManager.create_user — синхронный, acreate_user в Django нет.
    try:
        return User.objects.create_user(**kwargs)
    finally:
        connections.close_all()


@pytest.mark.asyncio
async def test_missing_token_closes_4401():
    seen = {}
    communicator = WebsocketCommunicator(_authed_app(seen), "/ws/probe/")
    connected, code = await communicator.connect()
    assert connected is False
    assert code == WS_CLOSE_UNAUTHORIZED
    assert "scope" not in seen


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_valid_access_sets_scope_user():
    user = await _create_user(email="ws@example.com", password=PASS)
    token = str(AccessToken.for_user(user))
    seen = {}
    communicator = WebsocketCommunicator(_authed_app(seen), f"/ws/probe/?token={token}")
    connected, _ = await communicator.connect()
    assert connected is True
    assert seen["scope"]["user"].pk == user.pk
    await communicator.disconnect()


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_blacklisted_access_closes_4401():
    user = await _create_user(email="ws-bl@example.com", password=PASS)
    token = str(AccessToken.for_user(user))
    await sync_to_async(BlacklistService.add)(token)
    seen = {}
    communicator = WebsocketCommunicator(_authed_app(seen), f"/ws/probe/?token={token}")
    connected, code = await communicator.connect()
    assert connected is False
    assert code == WS_CLOSE_UNAUTHORIZED
    assert "scope" not in seen


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_refresh_token_closes_4401():
    user = await _create_user(email="ws-rt@example.com", password=PASS)
    refresh = str(RefreshToken.for_user(user))
    seen = {}
    communicator = WebsocketCommunicator(
        _authed_app(seen), f"/ws/probe/?token={refresh}"
    )
    connected, code = await communicator.connect()
    assert connected is False
    assert code == WS_CLOSE_UNAUTHORIZED
    assert "scope" not in seen


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_inactive_user_closes_4401():
    user = await _create_user(
        email="inactive@example.com", password=PASS, is_active=False
    )
    token = str(AccessToken.for_user(user))
    seen = {}
    communicator = WebsocketCommunicator(_authed_app(seen), f"/ws/probe/?token={token}")
    connected, code = await communicator.connect()
    assert connected is False
    assert code == WS_CLOSE_UNAUTHORIZED
    assert "scope" not in seen
