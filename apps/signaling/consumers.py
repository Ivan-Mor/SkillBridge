"""Consumer сигналинга: релей offer/answer/ice, без смены статуса SessionLog."""

import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.db import connections
from django.db.models import Q

from session_logs.models import SessionLog

from .constants import SIGNAL_TYPES, WS_CLOSE_FORBIDDEN, session_group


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
        if not isinstance(content, dict) or content.get("type") not in SIGNAL_TYPES:
            return
        if not hasattr(self, "room_group_name"):
            return
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "session.signal",
                "sender_channel_name": self.channel_name,
                "payload": {**content, "from": self.scope["user"].pk},
            },
        )

    async def session_signal(self, event):
        payload = event["payload"]
        if payload.get("from") == self.scope["user"].pk:
            return
        await self.send_json(payload)
