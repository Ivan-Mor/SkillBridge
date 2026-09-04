"""Константы signaling: коды закрытия WS, типы кадров, имя группы."""

WS_CLOSE_FORBIDDEN = 4403

SIGNAL_TYPES = frozenset({"offer", "answer", "ice"})
CHAT_TYPE = "chat"


def session_group(session_id: int) -> str:
    return f"session_{session_id}"
