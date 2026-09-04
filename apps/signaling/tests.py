from channels.layers import get_channel_layer
from channels.routing import ProtocolTypeRouter, URLRouter
from config.asgi import application

from signaling.consumers import SessionConsumer
from signaling.middleware import JwtAuthMiddleware
from signaling.routing import websocket_urlpatterns


def test_asgi_application_routes_http_and_websocket():
    assert isinstance(application, ProtocolTypeRouter)
    mapping = application.application_mapping
    assert "http" in mapping
    assert "websocket" in mapping
    assert isinstance(mapping["websocket"], JwtAuthMiddleware)
    assert isinstance(mapping["websocket"].inner, URLRouter)


def test_websocket_session_route_registered():
    assert len(websocket_urlpatterns) == 1
    pattern = websocket_urlpatterns[0]
    assert "ws/sessions/<str:session_id>/" == str(pattern.pattern)
    assert pattern.callback.consumer_class is SessionConsumer


def test_channel_layer_is_configured():
    assert get_channel_layer() is not None
