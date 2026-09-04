import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from session_logs.models import ChatMessage, SessionLog
from skills.models import Skill

User = get_user_model()

URL = "/api/session-logs/"
PASS = "Pass1234!"


def _make_user(email):
    return User.objects.create_user(email=email, password=PASS)


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def mentor(db):
    return _make_user("mentor@example.com")


@pytest.fixture
def student(db):
    return _make_user("student@example.com")


@pytest.fixture
def stranger(db):
    return _make_user("stranger@example.com")


@pytest.fixture
def skill(db):
    return Skill.objects.create(title="Python", category=Skill.Category.PROGRAMMING)


@pytest.fixture
def mentor_client(api_client, mentor):
    api_client.force_authenticate(user=mentor)
    return api_client


@pytest.fixture
def authed_student(student):
    client = APIClient()
    client.force_authenticate(user=student)
    return client


def _offer(client, peer, skill, role="mentor"):
    return client.post(
        URL,
        {"role": role, "peer": peer.pk, "skill": skill.pk},
        format="json",
    )


def _leave_review(client, to_user, session_id, rating=5):
    return client.post(
        "/api/reviews/",
        {"to_user": to_user.pk, "session": session_id, "rating": rating},
        format="json",
    )


def _complete(mentor_client, student_client, mentor, student, skill):
    resp = _offer(mentor_client, student, skill, role="mentor")
    assert resp.status_code == 201
    sid = resp.data["id"]
    assert student_client.post(f"{URL}{sid}/accept/").status_code == 200
    assert mentor_client.post(f"{URL}{sid}/end/").status_code == 200
    assert _leave_review(mentor_client, student, sid).status_code == 201
    assert _leave_review(student_client, mentor, sid).status_code == 201
    assert mentor_client.post(f"{URL}{sid}/confirm/").status_code == 200
    done = student_client.post(f"{URL}{sid}/confirm/")
    assert done.status_code == 200
    assert done.data["status"] == "COMPLETED"
    return done


@pytest.mark.django_db
def test_create_offer_as_mentor(mentor_client, mentor, student, skill):
    resp = _offer(mentor_client, student, skill)
    assert resp.status_code == 201
    assert resp.data["status"] == "OFFERED"
    assert resp.data["mentor"] == mentor.pk
    assert resp.data["student"] == student.pk
    assert resp.data["offered_by"] == mentor.pk


@pytest.mark.django_db
def test_self_session_400(mentor_client, mentor, skill):
    resp = _offer(mentor_client, mentor, skill)
    assert resp.status_code == 400


@pytest.mark.django_db
def test_karma_block_student_create_400(authed_student, student, mentor, skill):
    student.karma_debt = 1
    student.save(update_fields=["karma_debt"])
    resp = _offer(authed_student, mentor, skill, role="student")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_karma_block_peer_as_student_400(mentor_client, student, skill):
    student.karma_debt = 1
    student.save(update_fields=["karma_debt"])
    resp = _offer(mentor_client, student, skill, role="mentor")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_list_only_own(mentor_client, mentor, student, stranger, skill):
    _offer(mentor_client, student, skill)
    other = APIClient()
    other.force_authenticate(user=stranger)
    _offer(other, student, skill)

    resp = mentor_client.get(URL)
    assert resp.status_code == 200
    assert resp.data["count"] == 1


@pytest.mark.django_db
def test_stranger_accept_404(mentor_client, student, stranger, skill):
    resp = _offer(mentor_client, student, skill)
    sid = resp.data["id"]
    client = APIClient()
    client.force_authenticate(user=stranger)
    assert client.post(f"{URL}{sid}/accept/").status_code == 404


@pytest.mark.django_db
def test_offerer_accept_400(mentor_client, student, skill):
    resp = _offer(mentor_client, student, skill)
    sid = resp.data["id"]
    assert mentor_client.post(f"{URL}{sid}/accept/").status_code == 400


@pytest.mark.django_db
def test_accept_end_confirm_flow(mentor_client, authed_student, mentor, student, skill):
    resp = _offer(mentor_client, student, skill)
    sid = resp.data["id"]

    acc = authed_student.post(f"{URL}{sid}/accept/")
    assert acc.status_code == 200
    assert acc.data["status"] == "ACCEPTED"

    ended = mentor_client.post(f"{URL}{sid}/end/")
    assert ended.status_code == 200
    assert ended.data["status"] == "RATING_PENDING"

    c0 = mentor_client.post(f"{URL}{sid}/confirm/")
    assert c0.status_code == 400

    assert _leave_review(mentor_client, student, sid).status_code == 201
    assert _leave_review(authed_student, mentor, sid).status_code == 201

    c1 = mentor_client.post(f"{URL}{sid}/confirm/")
    assert c1.status_code == 200
    assert c1.data["status"] == "RATING_PENDING"
    assert c1.data["mentor_confirmed"] is True

    c2 = authed_student.post(f"{URL}{sid}/confirm/")
    assert c2.status_code == 200
    assert c2.data["status"] == "COMPLETED"


@pytest.mark.django_db
def test_three_learn_increments_debt(
    mentor_client, authed_student, mentor, student, skill
):
    for _ in range(3):
        _complete(mentor_client, authed_student, mentor, student, skill)

    student.refresh_from_db()
    assert student.karma_debt == 1
    assert student.learn_unpaid == 0


@pytest.mark.django_db
def test_teach_decrements_debt(mentor_client, authed_student, mentor, student, skill):
    mentor.karma_debt = 1
    mentor.save(update_fields=["karma_debt"])
    _complete(mentor_client, authed_student, mentor, student, skill)

    mentor.refresh_from_db()
    assert mentor.karma_debt == 0


@pytest.mark.django_db
def test_unauthenticated_401(api_client):
    assert api_client.get(URL).status_code == 401


def _accepted_sid(mentor_client, authed_student, student, skill):
    resp = _offer(mentor_client, student, skill)
    assert resp.status_code == 201
    sid = resp.data["id"]
    assert authed_student.post(f"{URL}{sid}/accept/").status_code == 200
    return sid


@pytest.mark.django_db
def test_messages_list_own(mentor_client, authed_student, mentor, student, skill):
    sid = _accepted_sid(mentor_client, authed_student, student, skill)
    session = SessionLog.objects.get(pk=sid)
    msg = ChatMessage.objects.create(session=session, from_user=mentor, body="hello")

    listed = mentor_client.get(f"{URL}{sid}/messages/")
    assert listed.status_code == 200
    assert listed.data["count"] == 1
    row = listed.data["results"][0]
    assert row["id"] == msg.pk
    assert row["from_user"] == mentor.pk
    assert row["body"] == "hello"
    assert "created_at" in row


@pytest.mark.django_db
def test_messages_stranger_404(
    mentor_client, authed_student, mentor, student, stranger, skill
):
    sid = _accepted_sid(mentor_client, authed_student, student, skill)
    session = SessionLog.objects.get(pk=sid)
    ChatMessage.objects.create(session=session, from_user=mentor, body="secret")

    other = APIClient()
    other.force_authenticate(user=stranger)
    assert other.get(f"{URL}{sid}/messages/").status_code == 404
    own = other.get(URL)
    assert own.status_code == 200
    assert own.data["count"] == 0


@pytest.mark.django_db
def test_messages_page_one_is_newest(
    mentor_client, authed_student, mentor, student, skill
):
    sid = _accepted_sid(mentor_client, authed_student, student, skill)
    session = SessionLog.objects.get(pk=sid)
    messages = [
        ChatMessage.objects.create(session=session, from_user=mentor, body=f"m{i}")
        for i in range(21)
    ]

    listed = mentor_client.get(f"{URL}{sid}/messages/")
    assert listed.status_code == 200
    assert listed.data["count"] == 21
    results = listed.data["results"]
    assert len(results) == 20
    assert results[0]["id"] == messages[-1].pk
    assert results[0]["body"] == "m20"
    assert messages[0].pk not in {row["id"] for row in results}
