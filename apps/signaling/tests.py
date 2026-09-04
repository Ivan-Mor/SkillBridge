from channels.layers import get_channel_layer
from channels.routing import ProtocolTypeRouter, URLRouter
from config.asgi import application

from signaling.middleware import JwtAuthMiddleware
from signaling.routing import websocket_urlpatterns


def test_asgi_application_routes_http_and_websocket():
    assert isinstance(application, ProtocolTypeRouter)
    mapping = application.application_mapping
    assert "http" in mapping
    assert "websocket" in mapping
    assert isinstance(mapping["websocket"], JwtAuthMiddleware)
    assert isinstance(mapping["websocket"].inner, URLRouter)


def test_websocket_routes_empty_until_signaling_consumer():
    assert websocket_urlpatterns == []


def test_channel_layer_is_configured():
    assert get_channel_layer() is not None
