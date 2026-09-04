import pytest
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from config.asgi import application
from django.contrib.auth import get_user_model
from django.db import connections
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from session_logs.models import SessionLog
from signaling.constants import WS_CLOSE_FORBIDDEN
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


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_participant_accepted_connects():
    mentor, _, session = await _accepted_session()
    communicator = _communicator(mentor, session.pk)
    connected, _ = await communicator.connect()
    assert connected is True
    await communicator.disconnect()


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_stranger_closes_4403():
    _, _, session = await _accepted_session()
    stranger = await _create_user("stranger@example.com")
    communicator = _communicator(stranger, session.pk)
    connected, code = await communicator.connect()
    assert connected is False
    assert code == WS_CLOSE_FORBIDDEN


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_rating_pending_closes_4403():
    mentor = await _create_user("mentor@example.com")
    student = await _create_user("student@example.com")
    skill = await _create_skill()
    session = await _create_session(
        mentor, student, skill, SessionLog.Status.RATING_PENDING
    )
    communicator = _communicator(mentor, session.pk)
    connected, code = await communicator.connect()
    assert connected is False
    assert code == WS_CLOSE_FORBIDDEN


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_non_int_session_id_closes_4403():
    user = await _create_user("ws@example.com")
    communicator = _communicator(user, "not-an-id")
    connected, code = await communicator.connect()
    assert connected is False
    assert code == WS_CLOSE_FORBIDDEN


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_offer_relays_to_peer_without_echo():
    mentor, student, session = await _accepted_session()
    comm_a = _communicator(mentor, session.pk)
    comm_b = _communicator(student, session.pk)
    connected_a, _ = await comm_a.connect()
    connected_b, _ = await comm_b.connect()
    assert connected_a is True
    assert connected_b is True

    offer = {"type": "offer", "sdp": "v=0-test"}
    await comm_a.send_json_to(offer)
    received = await comm_b.receive_json_from()
    assert received["type"] == "offer"
    assert received["sdp"] == offer["sdp"]
    assert received["from"] == mentor.pk
    assert await comm_a.receive_nothing()

    await comm_a.disconnect()
    await comm_b.disconnect()


@pytest.mark.asyncio
@pytest.mark.django_db(transaction=True)
async def test_rest_end_after_signaling_sets_rating_pending():
    mentor, _, session = await _accepted_session()
    communicator = _communicator(mentor, session.pk)
    connected, _ = await communicator.connect()
    assert connected is True
    await communicator.disconnect()

    status_code, data = await _end_session_via_api(mentor, session.pk)
    assert status_code == 200
    assert data["status"] == "RATING_PENDING"
