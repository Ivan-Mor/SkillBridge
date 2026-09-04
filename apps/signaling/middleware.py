"""JWT для WebSocket: ?token=<access>, тот же blacklist что HTTP."""

from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser
from django.db import connections
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError

from accounts.authentication import JWTAuthentication

WS_CLOSE_UNAUTHORIZED = 4401


@database_sync_to_async
def authenticate_token(raw_token: str):
    try:
        authenticator = JWTAuthentication()
        validated_token = authenticator.get_validated_token(raw_token)
        return authenticator.get_user(validated_token)
    finally:
        # Thread-local коннект: close_old_connections живой не закрывает,
        # а WebsocketCommunicator ещё и патчит его в no-op.
        connections.close_all()


def _token_from_scope(scope):
    query_string = scope.get("query_string", b"").decode("utf-8")
    params = parse_qs(query_string)
    return params.get("token", [None])[0]


class JwtAuthMiddleware:
    """Ставит scope['user'] или закрывает сокет 4401 до accept."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] != "websocket":
            return await self.inner(scope, receive, send)

        scope = dict(scope)
        raw_token = _token_from_scope(scope)
        user = None
        if raw_token:
            try:
                user = await authenticate_token(raw_token)
            except (TokenError, AuthenticationFailed):
                user = None

        if user is None:
            scope["user"] = AnonymousUser()
            event = await receive()
            if event["type"] == "websocket.connect":
                await send({"type": "websocket.close", "code": WS_CLOSE_UNAUTHORIZED})
            return

        scope["user"] = user
        return await self.inner(scope, receive, send)
