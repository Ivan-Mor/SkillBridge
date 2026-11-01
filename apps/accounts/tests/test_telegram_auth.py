import hashlib
import hmac
import time
from unittest.mock import patch

import pytest
from allauth.socialaccount.models import SocialAccount
from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APIClient

from accounts.services import BlacklistService, TelegramAuthService

User = get_user_model()

URL_TELEGRAM_LINK = "/api/auth/telegram/link/"
URL_TELEGRAM_LOGIN = "/api/auth/telegram/"
URL_TELEGRAM_REFRESH = "/api/auth/refresh/"
BOT_TOKEN = "test-telegram-bot-token"


def _signed_telegram_data(**kwargs):
    """Создаёт тестовые данные Telegram с корректной HMAC-подписью."""
    data = {
        "id": 123456789,
        "first_name": "Test",
        "username": "test_user",
        "auth_date": int(time.time()),
        **kwargs,
    }

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(data.items())
    )
    secret_key = hashlib.sha256(BOT_TOKEN.encode()).digest()
    data["hash"] = hmac.new(
        secret_key,
        data_check_string.encode(),
        hashlib.sha256,
    ).hexdigest()

    return data


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="telegram@example.com",
        password="pass1234!",
    )


@pytest.fixture
def telegram_settings():
    with override_settings(
        TELEGRAM_LOGIN_ENABLED=True,
        TELEGRAM_BOT_TOKEN=BOT_TOKEN,
    ):
        yield


def _link_telegram_to_user(user, telegram_id="123456789"):
    return SocialAccount.objects.create(
        user=user,
        provider="telegram",
        uid=telegram_id,
    )


@pytest.mark.django_db
def test_telegram_signature_is_valid(telegram_settings):
    data = _signed_telegram_data()

    assert TelegramAuthService.verify(data) is True


@pytest.mark.django_db
def test_telegram_invalid_signature_is_rejected(telegram_settings):
    data = _signed_telegram_data()
    data["hash"] = "invalid-signature"

    assert TelegramAuthService.verify(data) is False


@pytest.mark.django_db
def test_telegram_expired_auth_date_is_rejected(telegram_settings):
    data = _signed_telegram_data(auth_date=int(time.time()) - 301)

    assert TelegramAuthService.verify(data) is False


@pytest.mark.django_db
def test_telegram_future_auth_date_is_rejected(telegram_settings):
    data = _signed_telegram_data(auth_date=int(time.time()) + 60)

    assert TelegramAuthService.verify(data) is False


@pytest.mark.django_db
def test_telegram_login_disabled(telegram_settings):
    with override_settings(TELEGRAM_LOGIN_ENABLED=False):
        data = _signed_telegram_data()

        assert TelegramAuthService.verify(data) is False


@pytest.mark.django_db
def test_telegram_link_success(api_client, user, telegram_settings):
    api_client.force_authenticate(user=user)
    data = _signed_telegram_data()

    response = api_client.post(URL_TELEGRAM_LINK, data, format="json")

    assert response.status_code == 200
    assert SocialAccount.objects.filter(
        provider="telegram",
        uid=str(data["id"]),
        user=user,
    ).exists()


@pytest.mark.django_db
def test_telegram_link_rejects_unauthenticated_user(
    api_client,
    telegram_settings,
):
    data = _signed_telegram_data()

    response = api_client.post(URL_TELEGRAM_LINK, data, format="json")

    assert response.status_code == 401


@pytest.mark.django_db
def test_telegram_link_rejects_blocked_user(
    api_client,
    user,
    telegram_settings,
):
    user.is_blocked = True
    user.save(update_fields=["is_blocked"])
    api_client.force_authenticate(user=user)

    response = api_client.post(
        URL_TELEGRAM_LINK,
        _signed_telegram_data(),
        format="json",
    )

    assert response.status_code == 403
    assert not SocialAccount.objects.filter(provider="telegram").exists()


@pytest.mark.django_db
def test_telegram_link_rejects_invalid_signature(
    api_client,
    user,
    telegram_settings,
):
    api_client.force_authenticate(user=user)
    data = _signed_telegram_data()
    data["hash"] = "invalid-signature"

    response = api_client.post(URL_TELEGRAM_LINK, data, format="json")

    assert response.status_code == 400
    assert not SocialAccount.objects.filter(provider="telegram").exists()


@pytest.mark.django_db
def test_telegram_link_timeout_fails_closed(
    api_client,
    user,
    telegram_settings,
):
    api_client.force_authenticate(user=user)

    with patch(
        "accounts.views.TelegramAuthService.verify",
        side_effect=TimeoutError,
    ):
        response = api_client.post(
            URL_TELEGRAM_LINK,
            _signed_telegram_data(),
            format="json",
        )

    assert response.status_code == 400
    assert not SocialAccount.objects.filter(provider="telegram").exists()


@pytest.mark.django_db
def test_telegram_cannot_be_linked_to_another_user(
    api_client,
    user,
    telegram_settings,
):
    another_user = User.objects.create_user(
        email="another@example.com",
        password="pass1234!",
    )
    telegram_id = "123456789"

    SocialAccount.objects.create(
        user=another_user,
        provider="telegram",
        uid=telegram_id,
    )

    api_client.force_authenticate(user=user)
    response = api_client.post(
        URL_TELEGRAM_LINK,
        _signed_telegram_data(),
        format="json",
    )

    assert response.status_code == 409

    account = SocialAccount.objects.get(
        provider="telegram",
        uid=telegram_id,
    )
    assert account.user == another_user


@pytest.mark.django_db
def test_telegram_relink_is_idempotent(
    api_client,
    user,
    telegram_settings,
):
    api_client.force_authenticate(user=user)
    data = _signed_telegram_data()

    first_response = api_client.post(
        URL_TELEGRAM_LINK,
        data,
        format="json",
    )
    second_response = api_client.post(
        URL_TELEGRAM_LINK,
        data,
        format="json",
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert SocialAccount.objects.filter(
        provider="telegram",
        uid=str(data["id"]),
    ).count() == 1

@pytest.mark.django_db
def test_telegram_login_success(api_client, user, telegram_settings):
    data = _signed_telegram_data()
    _link_telegram_to_user(user, str(data["id"]))

    response = api_client.post(
        URL_TELEGRAM_LOGIN,
        data,
        format="json",
    )

    assert response.status_code == 200
    assert "access" in response.data
    assert "refresh" in response.data


@pytest.mark.django_db
def test_telegram_login_rejects_unlinked_account(
    api_client,
    telegram_settings,
):
    response = api_client.post(
        URL_TELEGRAM_LOGIN,
        _signed_telegram_data(),
        format="json",
    )

    assert response.status_code == 401


@pytest.mark.django_db
def test_telegram_login_rejects_blocked_user(
    api_client,
    user,
    telegram_settings,
):
    user.is_blocked = True
    user.save(update_fields=["is_blocked"])
    data = _signed_telegram_data()
    _link_telegram_to_user(user, str(data["id"]))

    response = api_client.post(
        URL_TELEGRAM_LOGIN,
        data,
        format="json",
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_telegram_login_rejects_inactive_user(
    api_client,
    user,
    telegram_settings,
):
    user.is_active = False
    user.save(update_fields=["is_active"])
    data = _signed_telegram_data()
    _link_telegram_to_user(user, str(data["id"]))

    response = api_client.post(
        URL_TELEGRAM_LOGIN,
        data,
        format="json",
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_telegram_login_rejects_invalid_signature(
    api_client,
    user,
    telegram_settings,
):
    data = _signed_telegram_data()
    data["hash"] = "invalid-signature"
    _link_telegram_to_user(user, str(data["id"]))

    response = api_client.post(
        URL_TELEGRAM_LOGIN,
        data,
        format="json",
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_telegram_login_timeout_fails_closed(
    api_client,
    user,
    telegram_settings,
):
    data = _signed_telegram_data()
    _link_telegram_to_user(user, str(data["id"]))

    with patch(
        "accounts.views.TelegramAuthService.verify",
        side_effect=TimeoutError,
    ):
        response = api_client.post(
            URL_TELEGRAM_LOGIN,
            data,
            format="json",
        )

    assert response.status_code == 400


@pytest.mark.django_db
def test_telegram_login_disabled(api_client):
    with override_settings(TELEGRAM_LOGIN_ENABLED=False):
        response = api_client.post(
            URL_TELEGRAM_LOGIN,
            _signed_telegram_data(),
            format="json",
        )

    assert response.status_code == 403

@pytest.mark.django_db
def test_telegram_login_refresh_token_works(
    api_client,
    user,
    telegram_settings,
):
    data = _signed_telegram_data()
    _link_telegram_to_user(user, str(data["id"]))

    login_response = api_client.post(
        URL_TELEGRAM_LOGIN,
        data,
        format="json",
    )

    assert login_response.status_code == 200

    refresh_response = api_client.post(
        URL_TELEGRAM_REFRESH,
        {"refresh": login_response.data["refresh"]},
        format="json",
    )

    assert refresh_response.status_code == 200
    assert "access" in refresh_response.data

@pytest.mark.django_db
def test_telegram_login_refresh_token_works(
    api_client,
    user,
    telegram_settings,
):
    data = _signed_telegram_data()
    _link_telegram_to_user(user, str(data["id"]))

    login_response = api_client.post(
        URL_TELEGRAM_LOGIN,
        data,
        format="json",
    )

    assert login_response.status_code == 200

    refresh_response = api_client.post(
        URL_TELEGRAM_REFRESH,
        {"refresh": login_response.data["refresh"]},
        format="json",
    )

    assert refresh_response.status_code == 200
    assert "access" in refresh_response.data

@pytest.mark.django_db
def test_telegram_login_refresh_rejects_blacklisted_token(
    api_client,
    user,
    telegram_settings,
):
    data = _signed_telegram_data()
    _link_telegram_to_user(user, str(data["id"]))

    login_response = api_client.post(
        URL_TELEGRAM_LOGIN,
        data,
        format="json",
    )

    assert login_response.status_code == 200

    refresh_token = login_response.data["refresh"]
    BlacklistService.add(refresh_token)

    refresh_response = api_client.post(
        URL_TELEGRAM_REFRESH,
        {"refresh": refresh_token},
        format="json",
    )

    assert refresh_response.status_code == 401
