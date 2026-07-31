import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

User = get_user_model()

URL_LOGIN = "/api/auth/login/"
URL_REFRESH = "/api/auth/refresh/"
URL_VERIFY = "/api/auth/verify/"
URL_LOGOUT = "/api/auth/logout/"

EMAIL = "user@example.com"
PASSWORD = "pass1234!"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(email=EMAIL, password=PASSWORD)


@pytest.fixture(autouse=True)
def _isolate_cache():
    """Сбрасывать blacklist (cache) до и после каждого теста — изоляция."""
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
def test_login_valid_credentials(api_client, user):
    resp = api_client.post(
        URL_LOGIN, {"email": EMAIL, "password": PASSWORD}, format="json"
    )
    assert resp.status_code == 200
    assert "access" in resp.data
    assert "refresh" in resp.data


@pytest.mark.django_db
def test_login_invalid_password(api_client, user):
    resp = api_client.post(
        URL_LOGIN, {"email": EMAIL, "password": "wrong-password"}, format="json"
    )
    assert resp.status_code == 401


@pytest.mark.django_db
def test_refresh_returns_new_access(api_client, user):
    refresh = str(RefreshToken.for_user(user))
    resp = api_client.post(URL_REFRESH, {"refresh": refresh}, format="json")
    assert resp.status_code == 200
    assert "access" in resp.data


@pytest.mark.django_db
def test_verify_valid_access(api_client, user):
    access = str(AccessToken.for_user(user))
    resp = api_client.post(URL_VERIFY, {"token": access}, format="json")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_logout_blacklists_access(api_client, user):
    access = str(AccessToken.for_user(user))
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    resp = api_client.post(URL_LOGOUT)
    assert resp.status_code == 200

    # Тот же access на protected-эндпоинте → 401 "blacklisted"
    resp_again = api_client.post(URL_LOGOUT)
    assert resp_again.status_code == 401
    assert "blacklisted" in str(resp_again.data).lower()


@pytest.mark.django_db
def test_logout_blacklists_refresh(api_client, user):
    access = str(AccessToken.for_user(user))
    refresh = str(RefreshToken.for_user(user))
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    resp = api_client.post(URL_LOGOUT, {"refresh": refresh}, format="json")
    assert resp.status_code == 200

    # Тот же refresh → 401 "blacklisted"
    resp_refresh = api_client.post(URL_REFRESH, {"refresh": refresh}, format="json")
    assert resp_refresh.status_code == 401
    assert "blacklisted" in str(resp_refresh.data).lower()
