from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

User = get_user_model()

URL_REGISTER = "/api/auth/register/"
URL_ACTIVATE = "/api/auth/activate/"
URL_LOGIN = "/api/auth/login/"

EMAIL = "new@example.com"
PASSWORD = "Str0ng!Pass"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture(autouse=True)
def _eager_celery_locmem_email(settings):
    """Celery → синхронно (task send_activation_email выполнится сразу в
    процессе теста), email → locmem backend (письма в mail.outbox, без
    реальной отправки по SMTP)."""
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.CELERY_TASK_ALWAYS_EAGER_PROPAGATES = True
    # MAILERS вместо EMAIL_BACKEND (deprecated в Django 7.0).
    settings.MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        },
    }


# --- Register ---


@pytest.mark.django_db
def test_register_creates_inactive_user_and_sends_email(api_client):
    resp = api_client.post(
        URL_REGISTER,
        {"email": EMAIL, "password": PASSWORD, "password2": PASSWORD},
        format="json",
    )
    assert resp.status_code == 201
    assert resp.data["email"] == EMAIL

    user = User.objects.get(email=EMAIL)
    assert not user.is_active  # критерий приёмки Task 1.4: создан неактивным

    # Celery EAGER → task send_activation_email выполнен → письмо в outbox
    assert len(mail.outbox) == 1
    assert EMAIL in mail.outbox[0].to
    body = mail.outbox[0].body.lower()
    assert "activate" in body or "активир" in body


@pytest.mark.django_db
def test_register_duplicate_email_400(api_client, settings):
    settings.CAPTCHA_ENABLED = True
    email = "duplicate@example.com"

    User.objects.create_user(
        email=email,
        password=PASSWORD,
    )

    with patch("accounts.serializers.CaptchaService.verify") as verify:
        resp = api_client.post(
            URL_REGISTER,
            {
                "email": email,
                "password": PASSWORD,
                "password2": PASSWORD,
                "captcha_token": "valid-token",
            },
            format="json",
        )

    assert resp.status_code == 400
    assert "email" in resp.data
    verify.assert_not_called()


@pytest.mark.django_db
def test_register_password_mismatch_400(api_client):
    resp = api_client.post(
        URL_REGISTER,
        {"email": "x@example.com", "password": PASSWORD, "password2": "Other!Pass9"},
        format="json",
    )
    assert resp.status_code == 400
    assert "password2" in resp.data


@pytest.mark.django_db
def test_register_weak_password_400(api_client):
    # NumericPasswordValidator: только цифры — запрещено.
    resp = api_client.post(
        URL_REGISTER,
        {"email": "y@example.com", "password": "12345678", "password2": "12345678"},
        format="json",
    )
    assert resp.status_code == 400


@pytest.mark.django_db
def test_register_captcha_disabled_passes(api_client, settings):
    settings.CAPTCHA_ENABLED = False

    with patch("accounts.serializers.CaptchaService.verify") as verify:
        resp = api_client.post(
            URL_REGISTER,
            {
                "email": "captcha-off@example.com",
                "password": PASSWORD,
                "password2": PASSWORD,
            },
            format="json",
        )

    assert resp.status_code == 201
    verify.assert_not_called()


@pytest.mark.django_db
def test_register_captcha_enabled_without_token_400(api_client, settings):
    settings.CAPTCHA_ENABLED = True

    resp = api_client.post(
        URL_REGISTER,
        {
            "email": "captcha-missing@example.com",
            "password": PASSWORD,
            "password2": PASSWORD,
        },
        format="json",
    )

    assert resp.status_code == 400
    assert "captcha_token" in resp.data


@pytest.mark.django_db
def test_register_captcha_invalid_token_400(api_client, settings):
    settings.CAPTCHA_ENABLED = True

    with patch(
        "accounts.serializers.CaptchaService.verify",
        return_value=False,
    ) as verify:
        resp = api_client.post(
            URL_REGISTER,
            {
                "email": "captcha-invalid@example.com",
                "password": PASSWORD,
                "password2": PASSWORD,
                "captcha_token": "invalid-token",
            },
            format="json",
        )

    assert resp.status_code == 400
    assert "captcha_token" in resp.data
    verify.assert_called_once_with("invalid-token", ip="127.0.0.1")


@pytest.mark.django_db
def test_register_captcha_valid_token_201(api_client, settings):
    settings.CAPTCHA_ENABLED = True

    with patch(
        "accounts.serializers.CaptchaService.verify",
        return_value=True,
    ) as verify:
        resp = api_client.post(
            URL_REGISTER,
            {
                "email": "captcha-valid@example.com",
                "password": PASSWORD,
                "password2": PASSWORD,
                "captcha_token": "valid-token",
            },
            format="json",
        )

    assert resp.status_code == 201
    assert resp.data["email"] == "captcha-valid@example.com"
    verify.assert_called_once_with("valid-token", ip="127.0.0.1")


# --- Activate ---


@pytest.mark.django_db
def test_activate_valid_token_sets_active(api_client):
    user = User.objects.create_user(email=EMAIL, password=PASSWORD, is_active=False)
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    resp = api_client.post(URL_ACTIVATE, {"uid": uid, "token": token}, format="json")
    assert resp.status_code == 200

    user.refresh_from_db()
    assert user.is_active


@pytest.mark.django_db
def test_activate_invalid_token_400(api_client):
    user = User.objects.create_user(email=EMAIL, password=PASSWORD, is_active=False)
    uid = urlsafe_base64_encode(force_bytes(user.pk))

    resp = api_client.post(
        URL_ACTIVATE, {"uid": uid, "token": "bogus-token"}, format="json"
    )
    assert resp.status_code == 400
    assert "token" in resp.data


@pytest.mark.django_db
def test_activate_twice_second_fails(api_client):
    user = User.objects.create_user(email=EMAIL, password=PASSWORD, is_active=False)
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    first = api_client.post(URL_ACTIVATE, {"uid": uid, "token": token}, format="json")
    assert first.status_code == 200

    # После первой активации токен инвалидируется — default_token_generator
    # привязан к is_active/password/last_login.
    second = api_client.post(URL_ACTIVATE, {"uid": uid, "token": token}, format="json")
    assert second.status_code == 400


# --- Login в связке с активацией ---


@pytest.mark.django_db
def test_login_inactive_user_401(api_client):
    User.objects.create_user(email=EMAIL, password=PASSWORD, is_active=False)
    resp = api_client.post(
        URL_LOGIN, {"email": EMAIL, "password": PASSWORD}, format="json"
    )
    assert resp.status_code == 401


@pytest.mark.django_db
def test_login_after_activation_200(api_client):
    user = User.objects.create_user(email=EMAIL, password=PASSWORD, is_active=False)
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    api_client.post(URL_ACTIVATE, {"uid": uid, "token": token}, format="json")

    resp = api_client.post(
        URL_LOGIN, {"email": EMAIL, "password": PASSWORD}, format="json"
    )
    assert resp.status_code == 200
    assert "access" in resp.data
