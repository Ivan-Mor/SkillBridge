import json
from urllib.error import URLError
from urllib.parse import parse_qs
from unittest.mock import MagicMock, patch

import pytest

from accounts.services import CaptchaService


@pytest.fixture
def captcha_settings(settings):
    settings.CAPTCHA_ENABLED = True
    settings.CAPTCHA_SECRET_KEY = "test-secret"
    return settings


def mock_yandex_response(status="ok"):
    response = MagicMock()
    response.__enter__.return_value.read.return_value = json.dumps(
        {"status": status}
    ).encode("utf-8")
    return response


def test_verify_success(captcha_settings):
    with patch(
        "accounts.services.request.urlopen",
        return_value=mock_yandex_response("ok"),
    ) as urlopen:
        assert CaptchaService.verify("valid-token") is True

    urlopen.assert_called_once()
    assert urlopen.call_args.kwargs["timeout"] == 2


def test_verify_failed_status(captcha_settings):
    with patch(
        "accounts.services.request.urlopen",
        return_value=mock_yandex_response("failed"),
    ):
        assert CaptchaService.verify("invalid-token") is False


@pytest.mark.parametrize(
    "exception",
    [
        URLError("connection failed"),
        TimeoutError("request timed out"),
        ConnectionResetError("connection reset"),
    ],
)
def test_verify_network_error_returns_false(captcha_settings, exception):
    with patch(
        "accounts.services.request.urlopen",
        side_effect=exception,
    ):
        assert CaptchaService.verify("token") is False


def test_verify_malformed_json_returns_false(captcha_settings):
    response = MagicMock()
    response.__enter__.return_value.read.return_value = b"{invalid json"

    with patch("accounts.services.request.urlopen", return_value=response):
        assert CaptchaService.verify("token") is False


def test_verify_invalid_utf8_returns_false(captcha_settings):
    response = MagicMock()
    response.__enter__.return_value.read.return_value = b"\xff"

    with patch("accounts.services.request.urlopen", return_value=response):
        assert CaptchaService.verify("token") is False


def test_verify_empty_secret_returns_false(settings):
    settings.CAPTCHA_ENABLED = True
    settings.CAPTCHA_SECRET_KEY = ""

    with patch("accounts.services.request.urlopen") as urlopen:
        assert CaptchaService.verify("token") is False

    urlopen.assert_not_called()


def test_verify_disabled_does_not_call_yandex(settings):
    settings.CAPTCHA_ENABLED = False
    settings.CAPTCHA_SECRET_KEY = ""

    with patch("accounts.services.request.urlopen") as urlopen:
        assert CaptchaService.verify("token") is True

    urlopen.assert_not_called()


def test_verify_sends_urlencoded_form_and_optional_ip(captcha_settings):
    with patch(
        "accounts.services.request.urlopen",
        return_value=mock_yandex_response("ok"),
    ) as urlopen:
        assert CaptchaService.verify(
            "token with spaces",
            ip="192.0.2.10",
        ) is True

    req = urlopen.call_args.args[0]
    assert req.full_url == CaptchaService.VERIFY_URL
    assert req.get_method() == "POST"

    form_data = parse_qs(req.data.decode("utf-8"))
    assert form_data == {
        "secret": ["test-secret"],
        "token": ["token with spaces"],
        "ip": ["192.0.2.10"],
    }


def test_verify_without_ip_omits_ip_parameter(captcha_settings):
    with patch(
        "accounts.services.request.urlopen",
        return_value=mock_yandex_response("ok"),
    ) as urlopen:
        assert CaptchaService.verify("token") is True

    req = urlopen.call_args.args[0]
    form_data = parse_qs(req.data.decode("utf-8"))
    assert form_data == {
        "secret": ["test-secret"],
        "token": ["token"],
    }
