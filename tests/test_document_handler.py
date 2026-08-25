"""Regression tests: document uploads must not enter the typed-text summary flow."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Chat, Document, File, InlineKeyboardMarkup, Message, User
from app.bot.handlers.document_summary import (
    HasTelegramDocument,
    on_waiting_document,
)
from app.bot.handlers.summary import on_summary_send_document, on_waiting_invalid_summary
from app.bot.states.summary import SummaryStates
from app.locales.translator import get_text
from app.services.document_service import ExtractedDocument

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF_MIME = "application/pdf"
TXT_MIME = "text/plain"
FAKE_POINTS = [
    "Первый тезис документа",
    "Второй тезис документа",
    "Третий тезис документа",
]


def _fake_settings() -> SimpleNamespace:
    return SimpleNamespace(
        has_openai_api_key=True,
        max_document_size_mb=10,
        max_document_pages=100,
        max_document_chars=100000,
        min_document_text_chars=40,
        document_chunk_chars=10000,
        max_document_chunks=20,
        summary_min_points=3,
        summary_max_points=7,
        min_summary_chars=40,
        max_summary_chars=12000,
        openai_text_model="gpt-5.6-luna",
    )


def _user() -> User:
    return User(id=1, is_bot=False, first_name="Test")


def _chat() -> Chat:
    return Chat(id=1, type="private")


def _document_message(
    filename: str,
    mime_type: str,
    *,
    file_size: int = 2048,
    text: str | None = None,
) -> Message:
    return Message(
        message_id=10,
        date=datetime.now(timezone.utc),
        chat=_chat(),
        from_user=_user(),
        text=text,
        document=Document(
            file_id="file-id-1",
            file_unique_id="unique-1",
            file_name=filename,
            mime_type=mime_type,
            file_size=file_size,
        ),
    )


def _text_message(text: str) -> Message:
    return Message(
        message_id=11,
        date=datetime.now(timezone.utc),
        chat=_chat(),
        from_user=_user(),
        text=text,
    )


def _state_for(bot: Bot) -> FSMContext:
    return FSMContext(
        storage=MemoryStorage(),
        key=StorageKey(bot_id=bot.id, chat_id=1, user_id=1),
    )


def _patch_services(monkeypatch: pytest.MonkeyPatch, *, kind: str) -> dict[str, int]:
    calls = {"typed_summary": 0, "document_summary": 0}

    async def fake_user_language(user_id: int) -> str:
        return "ru"

    async def fake_create_document_summary(*args: Any, **kwargs: Any) -> list[str]:
        calls["document_summary"] += 1
        return list(FAKE_POINTS)

    async def fail_create_summary(*args: Any, **kwargs: Any) -> list[str]:
        calls["typed_summary"] += 1
        raise AssertionError("typed-text create_summary must not run for a document")

    monkeypatch.setattr("app.bot.handlers.summary.get_user_language", fake_user_language)
    monkeypatch.setattr("app.database.repository.get_user_language", fake_user_language)
    monkeypatch.setattr(
        "app.bot.handlers.document_summary.get_settings",
        _fake_settings,
    )
    monkeypatch.setattr("app.bot.handlers.summary.get_settings", _fake_settings)
    monkeypatch.setattr(
        "app.bot.handlers.document_summary.create_document_summary",
        fake_create_document_summary,
    )
    monkeypatch.setattr("app.bot.handlers.summary.create_summary", fail_create_summary)
    monkeypatch.setattr(
        "app.bot.handlers.document_summary.validate_document",
        lambda **kwargs: kind,
    )
    monkeypatch.setattr(
        "app.bot.handlers.document_summary.extract_text",
        lambda path, extracted_kind, limits: ExtractedDocument(
            text="Документ содержит достаточно текста для проверки языка.",
            kind=extracted_kind,
            pages=1 if extracted_kind == "pdf" else None,
            chars=80,
        ),
    )
    monkeypatch.setattr(
        "app.bot.handlers.document_summary.detect_document_language",
        lambda text: "ru",
    )
    return calls


def _install_download_mocks(bot: Bot, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_get_file(file_id: str) -> File:
        return File(file_id=file_id, file_unique_id="u1", file_path="documents/upload.bin")

    async def fake_download_file(file_path: str, destination: Path | None = None, **kwargs: Any) -> None:
        assert destination is not None
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"mocked-document-bytes")

    monkeypatch.setattr(bot, "get_file", fake_get_file)
    monkeypatch.setattr(bot, "download_file", fake_download_file)


def _collect_answers(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str | None, Any]]:
    captured: list[tuple[str | None, Any]] = []

    async def fake_answer(self: Message, text: str | None = None, **kwargs: Any) -> MagicMock:
        captured.append((text, kwargs.get("reply_markup")))
        return MagicMock()

    monkeypatch.setattr(Message, "answer", fake_answer)
    return captured


def _assert_document_result(captured: list[tuple[str | None, Any]]) -> None:
    texts = [text or "" for text, _ in captured]
    body = "\n".join(texts)
    assert get_text("processing_document", "ru") in body
    assert get_text("processing_summary", "ru") in body
    assert "1. " in body
    assert FAKE_POINTS[0] in body
    assert get_text("summary_word_question", "ru") in body
    assert get_text("waiting_invalid_summary", "ru") not in body
    assert get_text("send_text_for_summary", "ru") not in body
    translate_label = get_text("btn_translate_summary", "ru")
    labels: list[str] = []
    for _, markup in captured:
        if not isinstance(markup, InlineKeyboardMarkup):
            continue
        labels.extend(button.text for row in markup.inline_keyboard for button in row)
    assert translate_label in labels


@pytest.mark.parametrize(
    ("filename", "mime_type", "kind"),
    [
        ("notes.docx", DOCX_MIME, "docx"),
        ("notes.pdf", PDF_MIME, "pdf"),
        ("notes.txt", TXT_MIME, "txt"),
    ],
)
def test_waiting_document_handler_processes_file(
    monkeypatch: pytest.MonkeyPatch,
    filename: str,
    mime_type: str,
    kind: str,
) -> None:
    calls = _patch_services(monkeypatch, kind=kind)
    captured = _collect_answers(monkeypatch)

    async def run() -> None:
        bot = Bot(token="123456:TEST")
        try:
            _install_download_mocks(bot, monkeypatch)
            state = _state_for(bot)
            await state.set_state(SummaryStates.waiting_for_document)
            message = _document_message(filename, mime_type)
            await on_waiting_document(message, state, bot)
        finally:
            await bot.session.close()

    asyncio.run(run())
    _assert_document_result(captured)
    assert calls["document_summary"] == 1
    assert calls["typed_summary"] == 0


def test_waiting_for_text_document_is_rerouted_not_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _patch_services(monkeypatch, kind="docx")
    captured = _collect_answers(monkeypatch)

    async def run() -> None:
        bot = Bot(token="123456:TEST")
        try:
            _install_download_mocks(bot, monkeypatch)
            state = _state_for(bot)
            await state.set_state(SummaryStates.waiting_for_text)
            message = _document_message("notes.docx", DOCX_MIME)
            await on_waiting_invalid_summary(message, state, bot)
            current = await state.get_state()
            assert current is None
        finally:
            await bot.session.close()

    asyncio.run(run())
    _assert_document_result(captured)
    assert calls["document_summary"] == 1
    assert calls["typed_summary"] == 0


def test_send_document_sets_waiting_for_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_user_language(user_id: int) -> str:
        return "ru"

    monkeypatch.setattr("app.bot.handlers.summary.get_user_language", fake_user_language)

    async def run() -> None:
        state = FSMContext(
            storage=MemoryStorage(),
            key=StorageKey(bot_id=1, chat_id=1, user_id=1),
        )
        callback = MagicMock()
        callback.from_user.id = 1
        callback.answer = AsyncMock()
        callback.message = MagicMock(spec=Message)
        callback.message.edit_reply_markup = AsyncMock()
        callback.message.answer = AsyncMock()
        await on_summary_send_document(callback, state)
        current = await state.get_state()
        assert current is not None
        assert "waiting_for_document" in current

    asyncio.run(run())


def test_has_telegram_document_filter() -> None:
    async def run() -> None:
        matcher = HasTelegramDocument()
        assert await matcher(_document_message("notes.docx", DOCX_MIME)) is True
        assert await matcher(_text_message("hello")) is False

    asyncio.run(run())
