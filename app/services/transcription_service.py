"""OpenAI speech-to-text transcription."""

from __future__ import annotations

import inspect
import logging
import time
from pathlib import Path
from typing import Any

from openai import AsyncOpenAI

from app.locales.translator import is_supported_language
from app.logging_config import describe_exception
from app.services.openai_client import get_openai_client

logger = logging.getLogger(__name__)


class TranscriptionServiceError(Exception):
    """Raised when transcription cannot be completed."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def build_transcription_request_kwargs(
    create_fn: Any,
    model: str,
    audio_file: Any,
    language: str,
) -> dict[str, Any]:
    """Build official transcription kwargs, preferring `languages` over `language`."""
    kwargs: dict[str, Any] = {
        "model": model,
        "file": audio_file,
    }
    try:
        parameters = inspect.signature(create_fn).parameters
    except (TypeError, ValueError):
        parameters = {}

    if "languages" in parameters:
        kwargs["languages"] = [language]
    else:
        kwargs["extra_body"] = {"languages": [language]}
    return kwargs


def _map_openai_error(exc: BaseException) -> str:
    name = type(exc).__name__
    if name in {"AuthenticationError", "PermissionDeniedError"}:
        return "invalid_api_key"
    if name in {"APITimeoutError", "TimeoutError"}:
        return "timeout"
    if name in {
        "APIConnectionError",
        "RateLimitError",
        "InternalServerError",
        "APIStatusError",
        "APIError",
    }:
        return "openai_unavailable"
    return "unexpected"


def _extract_text(result: object) -> str:
    text = getattr(result, "text", None)
    if isinstance(text, str):
        return text.strip()
    if isinstance(result, dict):
        value = result.get("text")
        if isinstance(value, str):
            return value.strip()
    return ""


async def transcribe_audio(
    file_path: Path,
    language: str,
    *,
    client: AsyncOpenAI | None = None,
    model: str | None = None,
) -> str:
    """Transcribe a prepared audio file and return plain text only."""
    if not is_supported_language(language):
        raise TranscriptionServiceError("unexpected")

    path = Path(file_path)
    if not path.is_file() or path.stat().st_size == 0:
        raise TranscriptionServiceError("empty_or_corrupt")

    if client is None or model is None:
        from app.config import get_settings

        settings = get_settings()
        model = model or settings.openai_transcription_model
        client = client or get_openai_client()

    if client is None:
        raise TranscriptionServiceError("service_unavailable")

    create_fn = client.audio.transcriptions.create
    started = time.perf_counter()
    logger.info(
        "scenario=transcription action=openai_request model=%s language=%s attempts_budget=3",
        model,
        language,
    )
    try:
        with path.open("rb") as audio_file:
            kwargs = build_transcription_request_kwargs(
                create_fn,
                model=model,
                audio_file=audio_file,
                language=language,
            )
            result = await create_fn(**kwargs)
    except TranscriptionServiceError:
        raise
    except OSError as exc:
        logger.error(
            "scenario=transcription action=openai_error %s duration_ms=%s",
            describe_exception(exc),
            int((time.perf_counter() - started) * 1000),
        )
        raise TranscriptionServiceError("empty_or_corrupt") from exc
    except Exception as exc:
        mapped = _map_openai_error(exc)
        logger.error(
            "scenario=transcription action=openai_error %s mapped=%s duration_ms=%s",
            describe_exception(exc),
            mapped,
            int((time.perf_counter() - started) * 1000),
        )
        raise TranscriptionServiceError(mapped) from exc

    text = _extract_text(result)
    if not text:
        logger.warning(
            "scenario=transcription action=empty_transcription duration_ms=%s",
            int((time.perf_counter() - started) * 1000),
        )
        raise TranscriptionServiceError("empty_transcription")
    logger.info(
        "scenario=transcription action=openai_done duration_ms=%s",
        int((time.perf_counter() - started) * 1000),
    )
    return text
