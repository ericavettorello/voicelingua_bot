"""Temporary in-memory FSM payload for transcription, translation, and summaries."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from aiogram.fsm.context import FSMContext

from app.bot.states.transcription import TranscriptionStates
from app.logging_config import get_operation_id

LAST_TRANSCRIPTION_KEY = "last_transcription"
TRANSCRIPTION_LANGUAGE_KEY = "transcription_language"
SOURCE_LANGUAGE_KEY = "source_language"
TARGET_LANGUAGE_KEY = "target_language"
TRANSLATION_MODE_KEY = "translation_mode"
LAST_TRANSLATION_KEY = "last_translation"
TRANSLATION_TARGET_LANGUAGE_KEY = "translation_target_language"
LAST_SUMMARY_KEY = "last_summary"
SUMMARY_LANGUAGE_KEY = "summary_language"
SUMMARY_SOURCE_LANGUAGE_KEY = "summary_source_language"
SUMMARY_SOURCE_TYPE_KEY = "summary_source_type"
SUMMARY_CREATED_AT_KEY = "summary_created_at"
SUMMARY_TITLE_KEY = "summary_title"
SUMMARY_OPERATION_ID_KEY = "summary_operation_id"

MODE_TYPED = "typed"
MODE_TRANSCRIPTION = "transcription"
MODE_DOCUMENT = "document"
MODE_DOCUMENT_RETRANSLATE = "document_retranslate"

LAST_DOCUMENT_BLOCKS_KEY = "last_document_blocks"
LAST_DOCUMENT_KIND_KEY = "last_document_kind"
LAST_DOCUMENT_LANGUAGE_KEY = "last_document_language"
LAST_DOCUMENT_SOURCE_BYTES_KEY = "last_document_source_bytes"

TEMP_TEXT_KEYS = (
    LAST_TRANSCRIPTION_KEY,
    TRANSCRIPTION_LANGUAGE_KEY,
    LAST_TRANSLATION_KEY,
    TRANSLATION_TARGET_LANGUAGE_KEY,
    LAST_SUMMARY_KEY,
    SUMMARY_LANGUAGE_KEY,
    SUMMARY_SOURCE_LANGUAGE_KEY,
    SUMMARY_SOURCE_TYPE_KEY,
    SUMMARY_CREATED_AT_KEY,
    SUMMARY_TITLE_KEY,
    SUMMARY_OPERATION_ID_KEY,
)


@dataclass(frozen=True)
class StoredSummary:
    """Current user's in-memory key points and safe export metadata."""

    points: list[str]
    language: str
    source_type: str | None
    created_at: datetime
    title: str | None
    operation_id: str


async def _kept_temp_data(state: FSMContext) -> dict[str, object]:
    data = await state.get_data()
    return {key: data[key] for key in TEMP_TEXT_KEYS if key in data}


async def save_last_transcription(
    state: FSMContext,
    text: str,
    language: str,
) -> None:
    """Keep the latest transcription in memory only."""
    kept = await _kept_temp_data(state)
    kept[LAST_TRANSCRIPTION_KEY] = text
    kept[TRANSCRIPTION_LANGUAGE_KEY] = language
    await state.set_state(TranscriptionStates.result_ready)
    await state.set_data(kept)


async def get_last_transcription(state: FSMContext) -> tuple[str | None, str | None]:
    """Return the temporary transcription and its language, if present."""
    data = await state.get_data()
    text = data.get(LAST_TRANSCRIPTION_KEY)
    language = data.get(TRANSCRIPTION_LANGUAGE_KEY)
    if isinstance(text, str) and text and isinstance(language, str):
        return text, language
    return None, None


async def save_last_translation(
    state: FSMContext,
    text: str,
    language: str,
) -> None:
    """Keep the latest translation in memory only."""
    kept = await _kept_temp_data(state)
    kept[LAST_TRANSLATION_KEY] = text
    kept[TRANSLATION_TARGET_LANGUAGE_KEY] = language
    await state.set_state(None)
    await state.set_data(kept)


async def get_last_translation(state: FSMContext) -> tuple[str | None, str | None]:
    """Return the temporary translation and its language, if present."""
    data = await state.get_data()
    text = data.get(LAST_TRANSLATION_KEY)
    language = data.get(TRANSLATION_TARGET_LANGUAGE_KEY)
    if isinstance(text, str) and text and isinstance(language, str):
        return text, language
    return None, None


async def save_last_summary(
    state: FSMContext,
    points: list[str],
    language: str,
    *,
    source_type: str | None = None,
    created_at: datetime | None = None,
    title: str | None = None,
    operation_id: str | None = None,
) -> None:
    """Keep the latest key points in memory only."""
    kept = await _kept_temp_data(state)
    kept[LAST_SUMMARY_KEY] = list(points)
    kept[SUMMARY_LANGUAGE_KEY] = language
    kept[SUMMARY_SOURCE_TYPE_KEY] = source_type
    kept[SUMMARY_CREATED_AT_KEY] = (
        created_at or datetime.now(timezone.utc)
    ).isoformat()
    kept[SUMMARY_TITLE_KEY] = title
    kept[SUMMARY_OPERATION_ID_KEY] = operation_id or get_operation_id()
    await state.set_state(None)
    await state.set_data(kept)


async def get_last_summary(state: FSMContext) -> tuple[list[str] | None, str | None]:
    """Return the temporary key points and their language, if present."""
    data = await state.get_data()
    points = data.get(LAST_SUMMARY_KEY)
    language = data.get(SUMMARY_LANGUAGE_KEY)
    if (
        isinstance(points, list)
        and all(isinstance(item, str) and item for item in points)
        and isinstance(language, str)
    ):
        return points, language
    return None, None


async def get_stored_summary(state: FSMContext) -> StoredSummary | None:
    """Return current summary export data from this user's FSM context."""
    data = await state.get_data()
    points, language = await get_last_summary(state)
    if points is None or language is None:
        return None
    created_value = data.get(SUMMARY_CREATED_AT_KEY)
    try:
        created_at = datetime.fromisoformat(str(created_value))
    except (TypeError, ValueError):
        return None
    source_type = data.get(SUMMARY_SOURCE_TYPE_KEY)
    title = data.get(SUMMARY_TITLE_KEY)
    operation_id = data.get(SUMMARY_OPERATION_ID_KEY)
    return StoredSummary(
        points=list(points),
        language=language,
        source_type=source_type if isinstance(source_type, str) else None,
        created_at=created_at,
        title=title if isinstance(title, str) else None,
        operation_id=operation_id if isinstance(operation_id, str) else "op=system",
    )


async def save_last_document_structure(
    state: FSMContext,
    blocks: list[dict[str, object]],
    *,
    kind: str,
    language: str,
    source_language: str,
    target_language: str,
    source_bytes: bytes | None = None,
) -> None:
    """Keep the extracted document structure in memory only, never in SQLite."""
    kept = await _kept_temp_data(state)
    kept[LAST_DOCUMENT_BLOCKS_KEY] = blocks
    kept[LAST_DOCUMENT_KIND_KEY] = kind
    kept[LAST_DOCUMENT_LANGUAGE_KEY] = language
    kept[SOURCE_LANGUAGE_KEY] = source_language
    kept[TARGET_LANGUAGE_KEY] = target_language
    kept[TRANSLATION_MODE_KEY] = MODE_DOCUMENT
    if source_bytes:
        kept[LAST_DOCUMENT_SOURCE_BYTES_KEY] = source_bytes
    await state.set_state(None)
    await state.set_data(kept)


async def get_last_document_structure(
    state: FSMContext,
) -> tuple[list[dict[str, object]] | None, str | None, str | None]:
    """Return stored document blocks, kind, and source language, if present."""
    data = await state.get_data()
    blocks = data.get(LAST_DOCUMENT_BLOCKS_KEY)
    kind = data.get(LAST_DOCUMENT_KIND_KEY)
    language = data.get(LAST_DOCUMENT_LANGUAGE_KEY)
    if (
        isinstance(blocks, list)
        and blocks
        and isinstance(kind, str)
        and isinstance(language, str)
    ):
        return blocks, kind, language
    return None, None, None


async def get_last_document_source_bytes(state: FSMContext) -> bytes | None:
    """Return the original DOCX bytes kept in memory for a later re-translation."""
    data = await state.get_data()
    value = data.get(LAST_DOCUMENT_SOURCE_BYTES_KEY)
    if isinstance(value, (bytes, bytearray)) and value:
        return bytes(value)
    return None


async def clear_scenario(state: FSMContext) -> None:
    """Clear FSM state and any temporary texts."""
    await state.clear()
