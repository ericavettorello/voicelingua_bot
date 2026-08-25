"""Split long Telegram messages without breaking words when possible."""

from __future__ import annotations

TELEGRAM_MESSAGE_LIMIT = 4000


def split_message(text: str, max_length: int = TELEGRAM_MESSAGE_LIMIT) -> list[str]:
    """Split text into chunks that do not exceed max_length characters."""
    if max_length <= 0:
        raise ValueError("max_length must be positive")

    if len(text) <= max_length:
        return [text]

    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= max_length:
            chunks.append(remaining)
            break

        window = remaining[:max_length]
        split_at = window.rfind("\n")
        if split_at < max_length // 4:
            split_at = window.rfind(" ")
        if split_at <= 0:
            split_at = max_length
            chunk = remaining[:split_at]
            remaining = remaining[split_at:]
        else:
            chunk = remaining[:split_at].rstrip()
            remaining = remaining[split_at:].lstrip()
        chunks.append(chunk)

    return chunks
