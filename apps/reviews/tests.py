from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from reviews.models import Review

User = get_user_model()

URL = "/api/reviews/"
PASS = "Pass1234!"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(email="u@example.com", password=PASS)


@pytest.fixture
def other_user(db):
    return User.objects.create_user(email="other@example.com", password=PASS)


@pytest.fixture
def third_user(db):
    return User.objects.create_user(email="third@example.com", password=PASS)


@pytest.fixture
def authed_client(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client


@pytest.mark.django_db
def test_create_review(authed_client, user, other_user):
    resp = authed_client.post(
        URL,
        {"to_user": other_user.pk, "rating": 5, "comment": "Отличный ментор"},
        format="json",
    )
    assert resp.status_code == 201
    assert resp.data["rating"] == 5
    assert resp.data["from_user"] == user.pk
    assert resp.data["to_user"] == other_user.pk
    assert Review.objects.filter(from_user=user, to_user=other_user).count() == 1


@pytest.mark.django_db
def test_self_review_400(authed_client, user):
    resp = authed_client.post(URL, {"to_user": user.pk, "rating": 5}, format="json")
    assert resp.status_code == 400
    assert Review.objects.count() == 0


@pytest.mark.django_db
def test_duplicate_review_400(authed_client, user, other_user):
    authed_client.post(URL, {"to_user": other_user.pk, "rating": 4}, format="json")
    resp = authed_client.post(
        URL, {"to_user": other_user.pk, "rating": 5}, format="json"
    )
    assert resp.status_code == 400
    assert Review.objects.filter(from_user=user, to_user=other_user).count() == 1


@pytest.mark.django_db
def test_list_own_and_received(authed_client, user, other_user, third_user):
    Review.objects.create(from_user=user, to_user=other_user, rating=5)
    Review.objects.create(from_user=third_user, to_user=user, rating=4)
    Review.objects.create(from_user=other_user, to_user=third_user, rating=3)

    resp = authed_client.get(URL)
    assert resp.status_code == 200
    assert resp.data["count"] == 2
    ids = {item["id"] for item in resp.data["results"]}
    expected = set(
        Review.objects.filter(from_user=user).values_list("id", flat=True)
    ) | set(Review.objects.filter(to_user=user).values_list("id", flat=True))
    assert ids == expected


@pytest.mark.django_db
def test_avg_rating_updates_on_review_save_and_delete(user, other_user, third_user):
    profile = other_user.profile
    assert profile.avg_rating == Decimal("0.00")

    r1 = Review.objects.create(from_user=user, to_user=other_user, rating=5)
    profile.refresh_from_db()
    assert profile.avg_rating == Decimal("5.00")

    r2 = Review.objects.create(from_user=third_user, to_user=other_user, rating=3)
    profile.refresh_from_db()
    assert profile.avg_rating == Decimal("4.00")

    r1.delete()
    profile.refresh_from_db()
    assert profile.avg_rating == Decimal("3.00")

    r2.delete()
    profile.refresh_from_db()
    assert profile.avg_rating == Decimal("0.00")
