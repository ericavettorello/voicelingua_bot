"""Summary Word callback tests without real Telegram or OpenAI calls."""

from __future__ import annotations

import asyncio
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Message
from docx import Document

from app.bot.handlers.summary import (
    on_summary_target_selected,
    on_summary_word_no,
    on_summary_word_yes,
)
from app.bot.keyboards.summary import SummaryTranslateCallback
from app.bot.states.memory import (
    clear_scenario,
    get_stored_summary,
    save_last_summary,
)
from app.locales.translator import get_text


def _state(user_id: int = 1) -> FSMContext:
    return FSMContext(
        storage=MemoryStorage(),
        key=StorageKey(bot_id=1, chat_id=1, user_id=user_id),
    )


def _callback() -> MagicMock:
    callback = MagicMock()
    callback.from_user.id = 1
    callback.answer = AsyncMock()
    callback.message = MagicMock(spec=Message)
    callback.message.answer = AsyncMock(return_value=MagicMock())
    callback.message.edit_reply_markup = AsyncMock()
    callback.message.answer_document = AsyncMock(return_value=MagicMock())
    return callback


def _patch_interface_language(monkeypatch: pytest.MonkeyPatch, language: str = "en") -> None:
    async def fake_interface_language(user_id: int) -> str:
        return language

    monkeypatch.setattr(
        "app.bot.handlers.summary._interface_language",
        fake_interface_language,
    )


def test_word_file_sent_and_temp_file_removed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_interface_language(monkeypatch)
    callback = _callback()
    captured: dict[str, Any] = {}

    async def fake_send(document: Any, **kwargs: Any) -> MagicMock:
        captured["path"] = Path(document.path)
        captured["filename"] = document.filename
        captured["bytes"] = captured["path"].read_bytes()
        return MagicMock()

    callback.message.answer_document = fake_send

    async def run() -> None:
        state = _state()
        await save_last_summary(
            state,
            ["First current point", "Second current point", "Third current point"],
            "en",
            source_type="text",
        )
        await on_summary_word_yes(callback, state)
        stored = await get_stored_summary(state)
        assert stored is not None
        assert stored.points[0] == "First current point"

    asyncio.run(run())
    assert captured["filename"] == "key_points_en.docx"
    assert captured["bytes"][:2] == b"PK"
    assert not captured["path"].exists()


def test_temp_removed_and_summary_kept_after_telegram_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_interface_language(monkeypatch)
    callback = _callback()
    attempted_paths: list[Path] = []

    async def fail_send(document: Any, **kwargs: Any) -> None:
        attempted_paths.append(Path(document.path))
        raise RuntimeError("mock Telegram failure")

    callback.message.answer_document = fail_send

    async def run() -> None:
        state = _state()
        points = ["Point one", "Point two", "Point three"]
        await save_last_summary(state, points, "en", source_type="audio")
        await on_summary_word_yes(callback, state)
        stored = await get_stored_summary(state)
        assert stored is not None
        assert stored.points == points

    asyncio.run(run())
    assert attempted_paths
    assert all(not path.exists() for path in attempted_paths)
    answers = [call.args[0] for call in callback.message.answer.await_args_list if call.args]
    assert get_text("error_summary_word_send", "en") in answers


def test_creation_error_keeps_summary_and_allows_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_interface_language(monkeypatch)
    callback = _callback()
    attempted_paths: list[Path] = []

    def fail_create(*args: Any, **kwargs: Any) -> Path:
        attempted_paths.append(Path(args[3]))
        raise RuntimeError("mock DOCX failure")

    monkeypatch.setattr("app.bot.handlers.summary.create_summary_docx", fail_create)

    async def run() -> None:
        state = _state()
        await save_last_summary(
            state,
            ["Первый тезис", "Второй тезис", "Третий тезис"],
            "ru",
            source_type="document",
        )
        await on_summary_word_yes(callback, state)
        stored = await get_stored_summary(state)
        assert stored is not None
        assert stored.language == "ru"

    asyncio.run(run())
    assert attempted_paths
    assert all(not path.parent.exists() for path in attempted_paths)
    callback.message.answer_document.assert_not_awaited()
    answers = [call.args[0] for call in callback.message.answer.await_args_list if call.args]
    assert get_text("error_summary_word_creation", "en") in answers


def test_no_does_not_create_file_or_clear_points(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_interface_language(monkeypatch)
    callback = _callback()
    created: list[bool] = []

    def unexpected_create(*args: Any, **kwargs: Any) -> Path:
        created.append(True)
        raise AssertionError("No callback must not create a DOCX")

    monkeypatch.setattr("app.bot.handlers.summary.create_summary_docx", unexpected_create)

    async def run() -> None:
        state = _state()
        points = ["Uno", "Due", "Tre"]
        await save_last_summary(state, points, "it", source_type="text")
        await on_summary_word_no(callback, state)
        stored = await get_stored_summary(state)
        assert stored is not None
        assert stored.points == points

    asyncio.run(run())
    assert created == []
    callback.message.answer_document.assert_not_awaited()
    callback.message.edit_reply_markup.assert_awaited()


def test_missing_summary_is_localized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_interface_language(monkeypatch, "it")
    callback = _callback()

    async def run() -> None:
        await on_summary_word_yes(callback, _state())

    asyncio.run(run())
    answers = [call.args[0] for call in callback.message.answer.await_args_list if call.args]
    assert get_text("summary_word_unavailable", "it") in answers
    callback.message.answer_document.assert_not_awaited()


def test_translated_points_replace_exported_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_interface_language(monkeypatch)
    callback = _callback()
    callback_data = SummaryTranslateCallback(source="ru", target="en")
    exported: dict[str, bytes] = {}

    async def fake_translate(*args: Any, **kwargs: Any) -> list[str]:
        return ["Translated point one", "Translated point two", "Translated point three"]

    monkeypatch.setattr(
        "app.bot.handlers.summary.translate_summary_points",
        fake_translate,
    )
    monkeypatch.setattr(
        "app.bot.handlers.summary.get_settings",
        lambda: SimpleNamespace(
            has_openai_api_key=True,
            openai_text_model="mock-model",
            max_summary_chars=12000,
        ),
    )

    async def fake_send(document: Any, **kwargs: Any) -> MagicMock:
        exported["bytes"] = Path(document.path).read_bytes()
        return MagicMock()

    callback.message.answer_document = fake_send

    async def run() -> None:
        state = _state()
        await save_last_summary(
            state,
            ["Исходный тезис один", "Исходный тезис два", "Исходный тезис три"],
            "ru",
            source_type="text",
        )
        await on_summary_target_selected(callback, callback_data, state)
        stored = await get_stored_summary(state)
        assert stored is not None
        assert stored.language == "en"
        assert stored.source_type == "translation"
        await on_summary_word_yes(callback, state)

    asyncio.run(run())
    opened = Document(BytesIO(exported["bytes"]))
    text = "\n".join(paragraph.text for paragraph in opened.paragraphs)
    assert "Translated point one" in text
    assert "Исходный тезис один" not in text
    assert text.startswith("Key Points")


def test_word_export_logs_do_not_contain_points(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _patch_interface_language(monkeypatch)
    callback = _callback()
    secret_point = "CONFIDENTIAL_SUMMARY_POINT_48291"

    async def run() -> None:
        state = _state()
        await save_last_summary(
            state,
            [secret_point, "Safe second point", "Safe third point"],
            "en",
            source_type="text",
        )
        with caplog.at_level("INFO"):
            await on_summary_word_yes(callback, state)

    asyncio.run(run())
    assert secret_point not in caplog.text
    assert "scenario=summary_word_export action=begin" in caplog.text
    assert "scenario=summary_word_export action=sent" in caplog.text
    assert "scenario=summary_word_export action=temp_cleanup success=true" in caplog.text


def test_clear_scenario_removes_word_export_metadata() -> None:
    async def run() -> None:
        state = _state()
        await save_last_summary(
            state,
            ["One", "Two", "Three"],
            "en",
            source_type="translation",
        )
        assert await get_stored_summary(state) is not None
        await clear_scenario(state)
        assert await get_stored_summary(state) is None

    asyncio.run(run())
