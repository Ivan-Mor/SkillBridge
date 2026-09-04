"""Consumer сессии: релей SDP/ICE и чат с историей. Статус SessionLog не меняет."""

import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.db import connections
from django.db.models import Q

from session_logs.models import ChatMessage, SessionLog

from .constants import CHAT_TYPE, SIGNAL_TYPES, WS_CLOSE_FORBIDDEN, session_group


@database_sync_to_async
def user_may_join_session(user_id, session_id):
    try:
        return (
            SessionLog.objects.filter(
                pk=session_id,
                status=SessionLog.Status.ACCEPTED,
            )
            .filter(Q(mentor_id=user_id) | Q(student_id=user_id))
            .exists()
        )
    finally:
        connections.close_all()


@database_sync_to_async
def persist_chat_message(session_id, user_id, body):
    try:
        message = ChatMessage.objects.create(
            session_id=session_id,
            from_user_id=user_id,
            body=body,
        )
        return {
            "type": CHAT_TYPE,
            "id": message.pk,
            "from": message.from_user_id,
            "body": message.body,
            "created_at": message.created_at.isoformat(),
        }
    finally:
        connections.close_all()


class SessionConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        raw_session_id = self.scope["url_route"]["kwargs"].get("session_id")
        try:
            session_id = int(raw_session_id)
        except (TypeError, ValueError):
            await self.close(code=WS_CLOSE_FORBIDDEN)
            return

        user = self.scope["user"]
        if not await user_may_join_session(user.pk, session_id):
            await self.close(code=WS_CLOSE_FORBIDDEN)
            return

        self.session_id = session_id
        self.room_group_name = session_group(session_id)
        await self.accept()
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)

    async def disconnect(self, close_code):
        if hasattr(self, "room_group_name"):
            await self.channel_layer.group_discard(
                self.room_group_name, self.channel_name
            )

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        if not text_data:
            return
        try:
            content = await self.decode_json(text_data)
        except json.JSONDecodeError:
            return
        await self.receive_json(content, **kwargs)

    async def receive_json(self, content, **kwargs):
        if not isinstance(content, dict) or not hasattr(self, "room_group_name"):
            return
        msg_type = content.get("type")
        if msg_type == CHAT_TYPE:
            await self._relay_chat(content)
            return
        if msg_type not in SIGNAL_TYPES:
            return
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "session.signal",
                "payload": {**content, "from": self.scope["user"].pk},
            },
        )

    async def _relay_chat(self, content):
        body = content.get("body")
        if not isinstance(body, str):
            return
        body = body.strip()
        if not body or len(body) > ChatMessage.BODY_MAX_LENGTH:
            return
        payload = await persist_chat_message(
            self.session_id, self.scope["user"].pk, body
        )
        await self.channel_layer.group_send(
            self.room_group_name,
            {"type": "session.signal", "payload": payload},
        )

    async def session_signal(self, event):
        payload = event["payload"]
        msg_type = payload.get("type")
        if msg_type in SIGNAL_TYPES and payload.get("from") == self.scope["user"].pk:
            return
        await self.send_json(payload)
