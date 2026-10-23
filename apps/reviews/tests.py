from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from reviews.models import Review
from session_logs.models import SessionLog
from skills.models import Skill

User = get_user_model()

URL = "/api/reviews/"
SESSIONS_URL = "/api/session-logs/"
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
def skill(db):
    return Skill.objects.create(title="Python")


@pytest.fixture
def authed_client(api_client, user):
    api_client.force_authenticate(user=user)
    return api_client


def _pending_session(mentor, student, skill, offered_by=None):
    return SessionLog.objects.create(
        mentor=mentor,
        student=student,
        skill=skill,
        offered_by=offered_by or mentor,
        status=SessionLog.Status.RATING_PENDING,
    )


@pytest.mark.django_db
def test_create_review(authed_client, user, other_user, skill):
    session = _pending_session(user, other_user, skill)
    resp = authed_client.post(
        URL,
        {
            "to_user": other_user.pk,
            "session": session.pk,
            "rating": 5,
            "comment": "Отличный ментор",
        },
        format="json",
    )
    assert resp.status_code == 201
    assert resp.data["rating"] == 5
    assert resp.data["from_user"] == user.pk
    assert resp.data["to_user"] == other_user.pk
    assert resp.data["session"] == session.pk
    assert Review.objects.filter(from_user=user, session=session).count() == 1


@pytest.mark.django_db
def test_self_review_400(authed_client, user, other_user, skill):
    session = _pending_session(user, other_user, skill)
    resp = authed_client.post(
        URL,
        {"to_user": user.pk, "session": session.pk, "rating": 5},
        format="json",
    )
    assert resp.status_code == 400
    assert Review.objects.count() == 0


@pytest.mark.django_db
def test_stranger_session_400(authed_client, user, other_user, third_user, skill):
    session = _pending_session(other_user, third_user, skill)
    resp = authed_client.post(
        URL,
        {"to_user": other_user.pk, "session": session.pk, "rating": 5},
        format="json",
    )
    assert resp.status_code == 400
    assert Review.objects.count() == 0


@pytest.mark.django_db
def test_duplicate_review_same_session_400(authed_client, user, other_user, skill):
    session = _pending_session(user, other_user, skill)
    payload = {"to_user": other_user.pk, "session": session.pk, "rating": 4}
    authed_client.post(URL, payload, format="json")
    resp = authed_client.post(URL, {**payload, "rating": 5}, format="json")
    assert resp.status_code == 400
    assert Review.objects.filter(from_user=user, session=session).count() == 1


@pytest.mark.django_db
def test_list_own_and_received(authed_client, user, other_user, third_user, skill):
    s1 = _pending_session(user, other_user, skill)
    s2 = _pending_session(third_user, user, skill)
    s3 = _pending_session(other_user, third_user, skill)
    Review.objects.create(from_user=user, to_user=other_user, session=s1, rating=5)
    Review.objects.create(from_user=third_user, to_user=user, session=s2, rating=4)
    Review.objects.create(
        from_user=other_user, to_user=third_user, session=s3, rating=3
    )

    resp = authed_client.get(URL)
    assert resp.status_code == 200
    assert resp.data["count"] == 2
    ids = {item["id"] for item in resp.data["results"]}
    expected = set(
        Review.objects.filter(from_user=user).values_list("id", flat=True)
    ) | set(Review.objects.filter(to_user=user).values_list("id", flat=True))
    assert ids == expected


@pytest.mark.django_db
def test_avg_rating_and_reviews_count_via_signal(user, other_user, third_user, skill):
    profile = other_user.profile
    assert profile.avg_rating == Decimal("0.00")
    assert profile.reviews_count == 0

    s1 = _pending_session(user, other_user, skill)
    s2 = _pending_session(third_user, other_user, skill)
    r1 = Review.objects.create(from_user=user, to_user=other_user, session=s1, rating=5)
    profile.refresh_from_db()
    assert profile.avg_rating == Decimal("5.00")
    assert profile.reviews_count == 1

    Review.objects.create(
        from_user=third_user, to_user=other_user, session=s2, rating=3
    )
    profile.refresh_from_db()
    assert profile.avg_rating == Decimal("4.00")
    assert profile.reviews_count == 2

    r1.delete()
    profile.refresh_from_db()
    assert profile.avg_rating == Decimal("3.00")
    assert profile.reviews_count == 1


@pytest.mark.django_db
def test_confirm_without_review_400(user, other_user, skill):
    session = SessionLog.objects.create(
        mentor=user,
        student=other_user,
        skill=skill,
        offered_by=user,
        status=SessionLog.Status.RATING_PENDING,
    )
    client = APIClient()
    client.force_authenticate(user=user)
    resp = client.post(f"{SESSIONS_URL}{session.pk}/confirm/")
    assert resp.status_code == 400
    session.refresh_from_db()
    assert session.status == SessionLog.Status.RATING_PENDING


@pytest.mark.django_db
def test_both_reviews_then_confirm_completes(user, other_user, skill):
    session = SessionLog.objects.create(
        mentor=user,
        student=other_user,
        skill=skill,
        offered_by=user,
        status=SessionLog.Status.RATING_PENDING,
    )
    Review.objects.create(from_user=user, to_user=other_user, session=session, rating=5)
    Review.objects.create(from_user=other_user, to_user=user, session=session, rating=4)

    mentor_client = APIClient()
    mentor_client.force_authenticate(user=user)
    student_client = APIClient()
    student_client.force_authenticate(user=other_user)

    c1 = mentor_client.post(f"{SESSIONS_URL}{session.pk}/confirm/")
    assert c1.status_code == 200
    assert c1.data["status"] == "RATING_PENDING"

    c2 = student_client.post(f"{SESSIONS_URL}{session.pk}/confirm/")
    assert c2.status_code == 200
    assert c2.data["status"] == "COMPLETED"


@pytest.mark.django_db
def test_patch_rating_updates_review(authed_client, user, other_user, skill):
    # PATCH без to_user/session раньше падал с KeyError → 500.
    session = _pending_session(user, other_user, skill)
    review = Review.objects.create(
        from_user=user,
        to_user=other_user,
        session=session,
        rating=5,
    )

    resp = authed_client.patch(
        f"{URL}{review.pk}/",
        {"rating": 3},
        format="json",
    )

    assert resp.status_code == 200
    review.refresh_from_db()
    assert review.rating == 3


@pytest.mark.django_db
def test_update_cannot_change_to_user(
    authed_client,
    user,
    other_user,
    third_user,
    skill,
):
    session = _pending_session(user, other_user, skill)
    review = Review.objects.create(
        from_user=user,
        to_user=other_user,
        session=session,
        rating=5,
    )

    resp = authed_client.patch(
        f"{URL}{review.pk}/",
        {"to_user": third_user.pk},
        format="json",
    )

    assert resp.status_code == 400
    assert "to_user" in resp.data


@pytest.mark.django_db
def test_put_with_same_fields_updates_rating(authed_client, user, other_user, skill):
    session = _pending_session(user, other_user, skill)
    review = Review.objects.create(
        from_user=user,
        to_user=other_user,
        session=session,
        rating=5,
    )

    resp = authed_client.put(
        f"{URL}{review.pk}/",
        {
            "to_user": other_user.pk,
            "session": session.pk,
            "rating": 2,
            "comment": "изменил мнение",
        },
        format="json",
    )

    assert resp.status_code == 200
    review.refresh_from_db()
    assert review.rating == 2
