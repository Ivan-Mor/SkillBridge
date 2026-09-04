import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User

URL_CHANGE = "/api/auth/password/change/"
URL_LOGIN = "/api/auth/login/"
URL_ME = "/api/auth/me/"

EMAIL = "user@example.com"
OLD_PASSWORD = "StrongPassword123!"
NEW_PASSWORD = "NewStrongPassword456!"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(email=EMAIL, password=OLD_PASSWORD)


def authenticate(api_client, user):
    access = str(AccessToken.for_user(user))
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return access


@pytest.mark.django_db
def test_password_change_requires_authentication(api_client):
    resp = api_client.post(
        URL_CHANGE,
        {
            "old_password": OLD_PASSWORD,
            "new_password": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
        format="json",
    )
    assert resp.status_code == 401


@pytest.mark.django_db
def test_password_change_wrong_old_password_keeps_password(api_client, user):
    authenticate(api_client, user)
    resp = api_client.post(
        URL_CHANGE,
        {
            "old_password": "WrongPassword123!",
            "new_password": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
        format="json",
    )
    assert resp.status_code == 400

    user.refresh_from_db()
    assert user.check_password(OLD_PASSWORD)


@pytest.mark.django_db
def test_password_change_success_login_and_blacklist(api_client, user):
    old_access = authenticate(api_client, user)
    resp = api_client.post(
        URL_CHANGE,
        {
            "old_password": OLD_PASSWORD,
            "new_password": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
        format="json",
    )
    assert resp.status_code == 200

    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)

    api_client.credentials()
    login_new = api_client.post(
        URL_LOGIN,
        {"email": EMAIL, "password": NEW_PASSWORD},
        format="json",
    )
    assert login_new.status_code == 200

    login_old = api_client.post(
        URL_LOGIN,
        {"email": EMAIL, "password": OLD_PASSWORD},
        format="json",
    )
    assert login_old.status_code == 401

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {old_access}")
    me_resp = api_client.get(URL_ME)
    assert me_resp.status_code == 401
