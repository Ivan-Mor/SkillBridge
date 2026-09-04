import pytest
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from config.asgi import application
from django.contrib.auth import get_user_model
from django.db import connections
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from session_logs.models import ChatMessage, SessionLog
from skills.models import Skill

User = get_user_model()
PASS = "Pass1234!"


@database_sync_to_async
def _create_user(email):
    try:
        return User.objects.create_user(email=email, password=PASS)
    finally:
        connections.close_all()


@database_sync_to_async
def _create_skill():
    try:
        return Skill.objects.create(title="Python", category=Skill.Category.PROGRAMMING)
    finally:
        connections.close_all()


@database_sync_to_async
def _create_session(mentor, student, skill, status):
    try:
        return SessionLog.objects.create(
            mentor=mentor,
            student=student,
            skill=skill,
            offered_by=mentor,
            status=status,
        )
    finally:
        connections.close_all()


@database_sync_to_async
def _message_count(session_id):
    try:
        return ChatMessage.objects.filter(session_id=session_id).count()
    finally:
        connections.close_all()


@database_sync_to_async
def _list_messages_via_api(user, session_id):
    try:
        client = APIClient()
        client.force_authenticate(user=user)
        resp = client.get(f"/api/session-logs/{session_id}/messages/")
        return resp.status_code, dict(resp.data)
    finally:
        connections.close_all()


@database_sync_to_async
def _end_session_via_api(user, session_id):
    try:
        client = APIClient()
        client.force_authenticate(user=user)
        resp = client.post(f"/api/session-logs/{session_id}/end/")
        return resp.status_code, dict(resp.data)
    finally:
        connections.close_all()


async def _accepted_session():
    mentor = await _create_user("mentor@example.com")
    student = await _create_user("student@example.com")
    skill = await _create_skill()
    session = await _create_session(mentor, student, skill, SessionLog.Status.ACCEPTED)
    return mentor, student, session


def _communicator(user, session_id):
    token = str(AccessToken.for_user(user))
    return WebsocketCommunicator(
        application, f"/ws/sessions/{session_id}/?token={token}"
    )


def _assert_chat_payload(payload, *, sender_id, body):
    assert payload["type"] == "chat"
    assert payload["from"] == sender_id
    assert payload["body"] == body
    assert isinstance(payload["id"], int)
    assert isinstance(payload["created_at"], str)
    assert "T" in payload["created_at"]


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_chat_persists_and_echoes_to_author_and_peer():
    mentor, student, session = await _accepted_session()
    comm_a = _communicator(mentor, session.pk)
    comm_b = _communicator(student, session.pk)
    connected_a, _ = await comm_a.connect()
    connected_b, _ = await comm_b.connect()
    assert connected_a is True
    assert connected_b is True

    await comm_a.send_json_to({"type": "chat", "body": "  hi there  "})
    received_a = await comm_a.receive_json_from()
    received_b = await comm_b.receive_json_from()
    _assert_chat_payload(received_a, sender_id=mentor.pk, body="hi there")
    assert received_a == received_b
    assert await _message_count(session.pk) == 1

    status_code, data = await _list_messages_via_api(mentor, session.pk)
    assert status_code == 200
    assert data["count"] == 1
    row = data["results"][0]
    assert row["id"] == received_a["id"]
    assert row["from_user"] == mentor.pk
    assert row["body"] == "hi there"

    await comm_a.disconnect()
    await comm_b.disconnect()


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_empty_and_oversized_chat_are_dropped():
    mentor, student, session = await _accepted_session()
    comm_a = _communicator(mentor, session.pk)
    comm_b = _communicator(student, session.pk)
    await comm_a.connect()
    await comm_b.connect()

    for body in ("", "   ", "x" * (ChatMessage.BODY_MAX_LENGTH + 1)):
        await comm_a.send_json_to({"type": "chat", "body": body})
        assert await comm_a.receive_nothing()
        assert await comm_b.receive_nothing()

    await comm_a.send_json_to({"type": "chat"})
    assert await comm_a.receive_nothing()
    assert await comm_b.receive_nothing()
    assert await _message_count(session.pk) == 0

    await comm_a.disconnect()
    await comm_b.disconnect()


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_rest_end_after_chat_sets_rating_pending():
    mentor, student, session = await _accepted_session()
    comm_a = _communicator(mentor, session.pk)
    comm_b = _communicator(student, session.pk)
    await comm_a.connect()
    await comm_b.connect()

    await comm_a.send_json_to({"type": "chat", "body": "bye"})
    await comm_a.receive_json_from()
    await comm_b.receive_json_from()
    await comm_a.disconnect()
    await comm_b.disconnect()

    status_code, data = await _end_session_via_api(mentor, session.pk)
    assert status_code == 200
    assert data["status"] == "RATING_PENDING"
