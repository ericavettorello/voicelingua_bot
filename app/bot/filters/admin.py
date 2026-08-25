"""Server-side administrative access checks."""

from __future__ import annotations

from typing import Any

from app.config import Settings, get_settings


def is_private_chat(chat: Any) -> bool:
    """Return True only for Telegram private chats."""
    return getattr(chat, "type", None) == "private"


def is_admin_request(
    from_user: Any,
    chat: Any,
    *,
    settings: Settings | None = None,
) -> bool:
    """Check numeric Telegram ID and private-chat scope on the server."""
    resolved = settings or get_settings()
    user_id = getattr(from_user, "id", None)
    return (
        isinstance(user_id, int)
        and user_id in resolved.admin_telegram_ids
        and is_private_chat(chat)
    )
