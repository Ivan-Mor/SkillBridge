import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

URL_LOGIN = "/api/auth/login/"
URL_REFRESH = "/api/auth/refresh/"
URL_ME = "/api/auth/me/"

EMAIL = "blocked@example.com"
PASSWORD = "pass1234!"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(email=EMAIL, password=PASSWORD)


def _block(user):
    user.is_blocked = True
    user.save(update_fields=["is_blocked"])


@pytest.mark.django_db
def test_login_blocked_user_returns_403(api_client, user):
    _block(user)
    resp = api_client.post(URL_LOGIN, {"email": EMAIL, "password": PASSWORD}, format="json")
    assert resp.status_code == 403
    assert "access" not in resp.data


@pytest.mark.django_db
def test_refresh_blocked_user_returns_403(api_client, user):
    refresh = str(RefreshToken.for_user(user))
    _block(user)
    resp = api_client.post(URL_REFRESH, {"refresh": refresh}, format="json")
    assert resp.status_code == 403
    assert "access" not in resp.data


@pytest.mark.django_db
def test_blocked_user_access_token_rejected_on_protected_endpoint(api_client, user):
    access = str(RefreshToken.for_user(user).access_token)
    _block(user)  # блокировка ПОСЛЕ выдачи токена — доступ должен отрезаться сразу
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    resp = api_client.get(URL_ME)
    assert resp.status_code == 401


@pytest.mark.django_db
def test_unblocked_user_login_still_works(api_client, user):
    resp = api_client.post(URL_LOGIN, {"email": EMAIL, "password": PASSWORD}, format="json")
    assert resp.status_code == 200
    assert "access" in resp.data
