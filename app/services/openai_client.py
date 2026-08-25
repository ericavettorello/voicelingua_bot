"""Centralized AsyncOpenAI client."""

from __future__ import annotations

import logging

from openai import AsyncOpenAI

from app.config import get_settings

logger = logging.getLogger(__name__)

_client: AsyncOpenAI | None = None


def get_openai_client() -> AsyncOpenAI | None:
    """Return a shared AsyncOpenAI client, or None if no API key is configured."""
    global _client
    settings = get_settings()
    api_key = settings.openai_api_key.strip()
    if not api_key:
        return None
    if _client is None:
        _client = AsyncOpenAI(
            api_key=api_key,
            timeout=settings.openai_timeout_seconds,
            max_retries=2,
        )
        logger.debug(
            "openai_client_ready timeout=%s max_retries=%s",
            settings.openai_timeout_seconds,
            2,
        )
    return _client


def reset_openai_client() -> None:
    """Drop the cached client. Intended for tests."""
    global _client
    _client = None
