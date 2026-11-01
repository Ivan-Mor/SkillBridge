"""Проверка реального WebSocket-подключения к работающему Daphne."""

import base64
import os
import socket
import sys
from pathlib import Path
from uuid import uuid4

import django

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from rest_framework_simplejwt.tokens import AccessToken  # noqa: E402

from session_logs.models import SessionLog  # noqa: E402
from skills.models import Category, Skill  # noqa: E402


def main():
    user_model = get_user_model()
    suffix = uuid4().hex[:12]

    mentor = user_model.objects.create_user(
        email=f"ws-smoke-mentor-{suffix}@example.com",
        password="SmokeTest123!",
    )
    student = user_model.objects.create_user(
        email=f"ws-smoke-student-{suffix}@example.com",
        password="SmokeTest123!",
    )

    category = Category.objects.create(
        title=f"WS Smoke Category {suffix}",
        slug=f"ws-smoke-{suffix}",
    )

    skill = Skill.objects.create(
        title=f"WS Smoke {suffix}",
    )
    skill.categories.add(category)

    session = SessionLog.objects.create(
        mentor=mentor,
        student=student,
        skill=skill,
        offered_by=mentor,
        status=SessionLog.Status.ACCEPTED,
    )

    token = str(AccessToken.for_user(mentor))
    path = f"/ws/sessions/{session.pk}/?token={token}"

    websocket_key = base64.b64encode(os.urandom(16)).decode("ascii")

    request = (
        f"GET {path} HTTP/1.1\r\n"
        "Host: 127.0.0.1:8000\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {websocket_key}\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        "\r\n"
    )

    with socket.create_connection(("127.0.0.1", 8000), timeout=10) as conn:
        conn.settimeout(10)
        conn.sendall(request.encode("ascii"))

        response = bytearray()
        while b"\r\n\r\n" not in response:
            chunk = conn.recv(4096)
            if not chunk:
                break
            response.extend(chunk)

    headers = response.decode("latin-1", errors="replace")
    status_line = headers.split("\r\n", maxsplit=1)[0]

    if " 101 " not in status_line:
        raise RuntimeError(f"WebSocket handshake failed: {status_line}\n{headers}")

    print(
        "WebSocket smoke test passed: "
        f"Daphne accepted session {session.pk} for {mentor.email}"
    )


if __name__ == "__main__":
    main()
