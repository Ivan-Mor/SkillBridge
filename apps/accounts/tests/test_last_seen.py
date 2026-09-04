from datetime import timedelta

import pytest
from django.utils import timezone
from freezegun import freeze_time
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="lastseen@example.com",
        password="StrongPassword123!",
    )


def authenticate(api_client, user):
    access = str(AccessToken.for_user(user))
    api_client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {access}",
    )


@pytest.mark.django_db
def test_first_authenticated_request_sets_last_seen(api_client, user):
    assert user.last_seen is None

    authenticate(api_client, user)

    response = api_client.get("/api/auth/me/")

    assert response.status_code == 200

    user.refresh_from_db()

    assert user.last_seen is not None


@pytest.mark.django_db
def test_repeated_request_within_5_minutes_does_not_update_last_seen(
    api_client,
    user,
):
    authenticate(api_client, user)

    api_client.get("/api/auth/me/")

    user.refresh_from_db()
    first_last_seen = user.last_seen

    api_client.get("/api/auth/me/")

    user.refresh_from_db()

    assert user.last_seen == first_last_seen


@pytest.mark.django_db
def test_last_seen_updates_after_5_minutes(api_client, user):
    authenticate(api_client, user)

    first_time = timezone.now()

    with freeze_time(first_time):
        response = api_client.get("/api/auth/me/")

    assert response.status_code == 200

    user.refresh_from_db()
    first_last_seen = user.last_seen

    second_time = first_time + timedelta(minutes=6)

    with freeze_time(second_time):
        response = api_client.get("/api/auth/me/")

    assert response.status_code == 200

    user.refresh_from_db()

    assert user.last_seen > first_last_seen


@pytest.mark.django_db
def test_anonymous_request_does_not_set_last_seen(api_client, user):
    assert user.last_seen is None

    response = api_client.get("/api/skills/")

    assert response.status_code == 200

    user.refresh_from_db()

    assert user.last_seen is None


@pytest.mark.django_db
def test_health_with_jwt_does_not_update_last_seen(api_client, user):
    assert user.last_seen is None

    authenticate(api_client, user)
    response = api_client.get("/health/")

    assert response.status_code == 200

    user.refresh_from_db()

    assert user.last_seen is None
