import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

User = get_user_model()

URL_RESET = "/api/auth/password/reset/"
URL_RESET_CONFIRM = "/api/auth/password/reset/confirm/"
URL_LOGIN = "/api/auth/login/"

EMAIL = "user@example.com"
OLD_PASSWORD = "OldStr0ng!Pass"
NEW_PASSWORD = "NewStr0ng!Pass9"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    # Reset работает для активных юзеров (is_active=True по умолчанию).
    return User.objects.create_user(email=EMAIL, password=OLD_PASSWORD)


@pytest.fixture(autouse=True)
def _eager_celery_locmem_email(settings):
    """Celery → синхронно, email → locmem (письма в mail.outbox)."""
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.CELERY_TASK_ALWAYS_EAGER_PROPAGATES = True
    # MAILERS вместо EMAIL_BACKEND (deprecated в Django 7.0).
    settings.MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        },
    }


# --- Request ---


@pytest.mark.django_db
def test_reset_request_existing_user_sends_email(api_client, user):
    resp = api_client.post(URL_RESET, {"email": EMAIL}, format="json")
    assert resp.status_code == 200
    assert len(mail.outbox) == 1
    assert EMAIL in mail.outbox[0].to


@pytest.mark.django_db
def test_reset_request_nonexistent_email_always_200(api_client):
    # Security: одинаковый 200 для существующего/несуществующего email,
    # но письмо не уходит если юзера нет.
    resp = api_client.post(URL_RESET, {"email": "nobody@example.com"}, format="json")
    assert resp.status_code == 200
    assert len(mail.outbox) == 0


# --- Confirm ---


@pytest.mark.django_db
def test_reset_confirm_valid_sets_new_password(api_client, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    resp = api_client.post(
        URL_RESET_CONFIRM,
        {
            "uid": uid,
            "token": token,
            "new_password": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
        format="json",
    )
    assert resp.status_code == 200

    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
    assert not user.check_password(OLD_PASSWORD)


@pytest.mark.django_db
def test_reset_confirm_invalid_token_400(api_client, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    resp = api_client.post(
        URL_RESET_CONFIRM,
        {
            "uid": uid,
            "token": "bogus-token",
            "new_password": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
        format="json",
    )
    assert resp.status_code == 400
    assert "token" in resp.data


@pytest.mark.django_db
def test_reset_confirm_password_mismatch_400(api_client, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    resp = api_client.post(
        URL_RESET_CONFIRM,
        {
            "uid": uid,
            "token": token,
            "new_password": NEW_PASSWORD,
            "new_password2": "Different!Pass9",
        },
        format="json",
    )
    assert resp.status_code == 400
    assert "new_password2" in resp.data


@pytest.mark.django_db
def test_reset_confirm_weak_password_400(api_client, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    resp = api_client.post(
        URL_RESET_CONFIRM,
        {
            "uid": uid,
            "token": token,
            "new_password": "12345678",
            "new_password2": "12345678",
        },
        format="json",
    )
    assert resp.status_code == 400


@pytest.mark.django_db
def test_reset_confirm_twice_second_fails(api_client, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    first = api_client.post(
        URL_RESET_CONFIRM,
        {
            "uid": uid,
            "token": token,
            "new_password": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
        format="json",
    )
    assert first.status_code == 200

    # После set_password токен инвалидируется — PasswordResetTokenGenerator
    # привязан к password user'а.
    second = api_client.post(
        URL_RESET_CONFIRM,
        {
            "uid": uid,
            "token": token,
            "new_password": "OtherX!Pass9",
            "new_password2": "OtherX!Pass9",
        },
        format="json",
    )
    assert second.status_code == 400


@pytest.mark.django_db
def test_login_with_new_password_after_reset(api_client, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    api_client.post(
        URL_RESET_CONFIRM,
        {
            "uid": uid,
            "token": token,
            "new_password": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
        format="json",
    )

    resp = api_client.post(
        URL_LOGIN, {"email": EMAIL, "password": NEW_PASSWORD}, format="json"
    )
    assert resp.status_code == 200
    assert "access" in resp.data
