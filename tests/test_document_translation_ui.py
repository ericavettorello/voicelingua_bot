"""Tests for document translation FSM, keyboards, routing, and handlers."""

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

from app.bot.handlers.document_translation import on_waiting_translation_document
from app.bot.handlers.start import cmd_cancel, cmd_start
from app.bot.handlers.translation import (
    on_direction_selected,
    on_translation_send_document,
    on_translation_type_text,
    on_waiting_invalid_translation,
    on_waiting_text,
)
from app.bot.keyboards.translation import (
    TranslateDirectionCallback,
    TranslationActionCallback,
    document_translation_result_keyboard,
    translation_source_keyboard,
)
from app.bot.states.memory import (
    LAST_DOCUMENT_BLOCKS_KEY,
    MODE_TYPED,
    clear_scenario,
    get_last_document_structure,
    save_last_document_structure,
)
from app.bot.states.summary import SummaryStates
from app.bot.states.translation import TranslationStates
from app.locales.translator import get_text
from app.services.document_translation_service import (
    DocumentBlock,
    DocumentStructure,
    DocumentTranslationError,
    blocks_to_dicts,
)
from tests.test_document_translation_service import EN_BODY, RU_BODY, _save_docx

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _user() -> User:
    return User(id=1, is_bot=False, first_name="Test")


def _chat() -> Chat:
    return Chat(id=1, type="private")


def _state() -> FSMContext:
    return FSMContext(
        storage=MemoryStorage(),
        key=StorageKey(bot_id=1, chat_id=1, user_id=1),
    )


def _callback(action: str | None = None, *, source: str = "ru", target: str = "en") -> MagicMock:
    callback = MagicMock()
    callback.from_user.id = 1
    callback.answer = AsyncMock()
    callback.message = MagicMock(spec=Message)
    callback.message.edit_reply_markup = AsyncMock()
    callback.message.answer = AsyncMock()
    callback.message.answer_document = AsyncMock()
    callback.message.edit_text = AsyncMock()
    if action is None:
        callback.data = TranslateDirectionCallback(source=source, target=target).pack()
    else:
        callback.data = TranslationActionCallback(action=action).pack()
    return callback


def _fake_settings() -> SimpleNamespace:
    return SimpleNamespace(
        has_openai_api_key=True,
        max_document_size_mb=10,
        max_document_pages=100,
        max_document_chars=100000,
        min_document_text_chars=40,
        document_chunk_chars=10000,
        max_document_chunks=20,
        max_document_translation_chars=50000,
        document_translation_chunk_chars=8000,
        max_document_translation_chunks=20,
        document_translation_timeout_seconds=300.0,
        docx_translation_max_output_tokens=6000,
        docx_translation_batch_max_units=8,
        docx_translation_batch_max_chars=4000,
        docx_translation_max_retries=2,
        docx_translation_single_retry=True,
        docx_translation_reasoning_effort="low",
        openai_text_model="gpt-5.6-luna",
        max_translation_chars=12000,
    )


def test_translation_source_keyboard_localized() -> None:
    for language in ("ru", "en", "it"):
        keyboard = translation_source_keyboard(language)
        labels = [button.text for row in keyboard.inline_keyboard for button in row]
        assert labels[0] == get_text("btn_translation_type_text", language)
        assert labels[1] == get_text("btn_translation_send_document", language)
        assert labels[2] == get_text("btn_cancel", language)


def test_document_translation_result_keyboard_localized() -> None:
    for language in ("ru", "en", "it"):
        keyboard = document_translation_result_keyboard(language)
        labels = [button.text for row in keyboard.inline_keyboard for button in row]
        assert labels[0] == get_text("btn_translate_document_other", language)
        assert labels[1] == get_text("btn_translation_another_document", language)
        assert labels[2] == get_text("btn_result_main_menu", language)


def test_translation_and_summary_document_states_are_distinct() -> None:
    assert TranslationStates.waiting_for_document.state != SummaryStates.waiting_for_document.state
    assert TranslationStates.processing_document.state is not None
    assert TranslationStates.confirming_language.state is not None
    assert TranslationStates.waiting_for_source.state is not None


def test_choose_upload_document_sets_waiting_for_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_user_language(user_id: int) -> str:
        return "ru"

    monkeypatch.setattr("app.bot.handlers.translation.get_user_language", fake_user_language)
    monkeypatch.setattr(
        "app.bot.handlers.document_translation.get_user_language",
        fake_user_language,
    )

    async def run() -> None:
        state = _state()
        await state.set_state(TranslationStates.waiting_for_source)
        await state.update_data(source_language="ru", target_language="en")
        callback = _callback("send_document")
        await on_translation_send_document(callback, state)
        current = await state.get_state()
        assert current == TranslationStates.waiting_for_document.state

    asyncio.run(run())


def test_direction_then_type_text_keeps_typed_flow(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_user_language(user_id: int) -> str:
        return "en"

    monkeypatch.setattr("app.bot.handlers.translation.get_user_language", fake_user_language)

    async def run() -> None:
        state = _state()
        callback = _callback(source="en", target="it")
        await on_direction_selected(
            callback,
            TranslateDirectionCallback(source="en", target="it"),
            state,
        )
        assert await state.get_state() == TranslationStates.waiting_for_source.state
        type_callback = _callback("type_text")
        type_callback.message = callback.message
        await on_translation_type_text(type_callback, state)
        assert await state.get_state() == TranslationStates.waiting_for_text.state

    asyncio.run(run())


def test_start_and_cancel_clear_document_translation_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_user_language(user_id: int) -> str:
        return "ru"

    monkeypatch.setattr("app.bot.handlers.start.get_user_language", fake_user_language)

    async def run() -> None:
        state = _state()
        await save_last_document_structure(
            state,
            [{"id": "block_1", "kind": "paragraph", "text": "x", "translatable": True}],
            kind="txt",
            language="ru",
            source_language="ru",
            target_language="en",
        )
        await state.set_state(TranslationStates.waiting_for_document)
        message = MagicMock(spec=Message)
        message.from_user = _user()
        message.answer = AsyncMock()
        await cmd_cancel(message, state)
        assert await state.get_state() is None
        assert await get_last_document_structure(state) == (None, None, None)

        await state.set_state(TranslationStates.confirming_language)
        await cmd_start(message, state)
        assert await state.get_state() is None

    asyncio.run(run())


def test_document_in_waiting_for_text_is_not_translated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_user_language(user_id: int) -> str:
        return "ru"

    monkeypatch.setattr("app.bot.handlers.translation.get_user_language", fake_user_language)
    captured: list[str] = []

    async def fake_answer(self: Message, text: str | None = None, **kwargs: Any) -> MagicMock:
        captured.append(text or "")
        return MagicMock()

    monkeypatch.setattr(Message, "answer", fake_answer)

    async def run() -> None:
        state = _state()
        await state.set_state(TranslationStates.waiting_for_text)
        message = Message(
            message_id=10,
            date=datetime.now(timezone.utc),
            chat=_chat(),
            from_user=_user(),
            document=Document(
                file_id="file-id-1",
                file_unique_id="unique-1",
                file_name="notes.docx",
                mime_type=DOCX_MIME,
                file_size=2048,
            ),
        )
        await on_waiting_invalid_translation(message)
        current = await state.get_state()
        assert current == TranslationStates.waiting_for_text.state

    asyncio.run(run())
    assert get_text("waiting_invalid_translation", "ru") in captured


def _document_message(filename: str, mime_type: str, file_size: int = 2048) -> Message:
    return Message(
        message_id=20,
        date=datetime.now(timezone.utc),
        chat=_chat(),
        from_user=_user(),
        document=Document(
            file_id="file-id-1",
            file_unique_id="unique-1",
            file_name=filename,
            mime_type=mime_type,
            file_size=file_size,
        ),
    )


def _install_download(bot: Bot, monkeypatch: pytest.MonkeyPatch, payload: bytes) -> None:
    async def fake_get_file(file_id: str) -> File:
        return File(file_id=file_id, file_unique_id="u1", file_path="documents/upload.bin")

    async def fake_download_file(
        file_path: str,
        destination: Path | None = None,
        **kwargs: Any,
    ) -> None:
        assert destination is not None
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)

    monkeypatch.setattr(bot, "get_file", fake_get_file)
    monkeypatch.setattr(bot, "download_file", fake_download_file)


def test_waiting_document_sends_translated_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _save_docx(tmp_path / "ru.docx", paragraphs=[RU_BODY])
    payload = source.read_bytes()
    sent: list[Any] = []
    answers: list[str] = []

    async def fake_user_language(user_id: int) -> str:
        return "ru"

    async def fake_translate_docx(source_path, output_directory, source_language, target_language, **kwargs):
        from app.services.document_translation_service import TranslatedDocumentFile

        dest = Path(output_directory) / "translated_ru_en.docx"
        dest.write_bytes(Path(source_path).read_bytes())
        return (
            TranslatedDocumentFile(
                path=dest,
                filename="translated_ru_en.docx",
                kind="docx",
                chars=80,
                blocks=1,
                batches=1,
            ),
            0,
        )

    monkeypatch.setattr(
        "app.bot.handlers.document_translation.get_user_language",
        fake_user_language,
    )
    monkeypatch.setattr("app.bot.handlers.document_translation.get_settings", _fake_settings)
    monkeypatch.setattr(
        "app.bot.handlers.document_translation.translate_docx_document",
        fake_translate_docx,
    )

    async def fake_answer(self: Message, text: str | None = None, **kwargs: Any) -> MagicMock:
        answers.append(text or "")
        mock = MagicMock()
        mock.edit_text = AsyncMock()
        return mock

    async def fake_answer_document(self: Message, document: Any, **kwargs: Any) -> MagicMock:
        sent.append((document, kwargs.get("caption"), kwargs.get("reply_markup")))
        return MagicMock()

    monkeypatch.setattr(Message, "answer", fake_answer)
    monkeypatch.setattr(Message, "answer_document", fake_answer_document)

    async def run() -> None:
        bot = Bot(token="123456:TEST")
        try:
            _install_download(bot, monkeypatch, payload)
            state = FSMContext(
                storage=MemoryStorage(),
                key=StorageKey(bot_id=bot.id, chat_id=1, user_id=1),
            )
            await state.set_state(TranslationStates.waiting_for_document)
            await state.update_data(source_language="ru", target_language="en")
            await on_waiting_translation_document(
                _document_message("notes.docx", DOCX_MIME, file_size=len(payload)),
                state,
                bot,
            )
            stored, kind, language = await get_last_document_structure(state)
            assert kind == "docx"
            assert language == "ru"
            assert stored
        finally:
            await bot.session.close()

    asyncio.run(run())
    assert sent
    _document, caption, markup = sent[0]
    assert caption == get_text("document_translation_done", "ru")
    assert isinstance(markup, InlineKeyboardMarkup)
    assert get_text("document_translation_started", "ru") in answers
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert get_text("btn_translate_document_other", "ru") in labels


def test_wrong_language_keeps_waiting_for_document(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _save_docx(tmp_path / "en.docx", paragraphs=[EN_BODY])
    payload = source.read_bytes()
    answers: list[str] = []

    async def fake_user_language(user_id: int) -> str:
        return "ru"

    async def fail_translate(*args: Any, **kwargs: Any) -> dict[str, str]:
        raise AssertionError("translation must not start when the language is wrong")

    monkeypatch.setattr(
        "app.bot.handlers.document_translation.get_user_language",
        fake_user_language,
    )
    monkeypatch.setattr("app.bot.handlers.document_translation.get_settings", _fake_settings)
    monkeypatch.setattr(
        "app.bot.handlers.document_translation.translate_docx_document",
        fail_translate,
    )

    async def fake_answer(self: Message, text: str | None = None, **kwargs: Any) -> MagicMock:
        answers.append(text or "")
        return MagicMock()

    monkeypatch.setattr(Message, "answer", fake_answer)
    monkeypatch.setattr(Message, "answer_document", AsyncMock())

    async def run() -> None:
        bot = Bot(token="123456:TEST")
        try:
            _install_download(bot, monkeypatch, payload)
            state = FSMContext(
                storage=MemoryStorage(),
                key=StorageKey(bot_id=bot.id, chat_id=1, user_id=1),
            )
            await state.set_state(TranslationStates.waiting_for_document)
            await state.update_data(source_language="ru", target_language="en")
            await on_waiting_translation_document(
                _document_message("notes.docx", DOCX_MIME, file_size=len(payload)),
                state,
                bot,
            )
            assert await state.get_state() == TranslationStates.waiting_for_document.state
        finally:
            await bot.session.close()

    asyncio.run(run())
    assert any("не совпадает" in text for text in answers)


def test_incomplete_translation_does_not_send_file(monkeypatch: pytest.MonkeyPatch) -> None:
    answers: list[str] = []
    sent: list[Any] = []

    async def fake_user_language(user_id: int) -> str:
        return "en"

    async def fail_translate(*args: Any, **kwargs: Any) -> dict[str, str]:
        raise DocumentTranslationError("incomplete")

    monkeypatch.setattr(
        "app.bot.handlers.document_translation.get_user_language",
        fake_user_language,
    )
    monkeypatch.setattr("app.bot.handlers.document_translation.get_settings", _fake_settings)
    monkeypatch.setattr(
        "app.bot.handlers.document_translation.translate_document_structure",
        fail_translate,
    )

    async def fake_answer(*args: Any, **kwargs: Any) -> MagicMock:
        text = kwargs.get("text")
        if not isinstance(text, str):
            candidates = [item for item in args if isinstance(item, str)]
            text = candidates[-1] if candidates else ""
        answers.append(text)
        mock = MagicMock()
        mock.edit_text = AsyncMock()
        return mock

    async def fake_answer_document(*args: Any, **kwargs: Any) -> MagicMock:
        sent.append(args[-1] if args else kwargs.get("document"))
        return MagicMock()

    monkeypatch.setattr(Message, "answer", fake_answer)
    monkeypatch.setattr(Message, "answer_document", fake_answer_document)

    from app.bot.handlers.document_translation import _translate_and_send

    async def run() -> None:
        state = _state()
        await state.set_state(TranslationStates.waiting_for_document)
        message = MagicMock(spec=Message)
        message.answer = fake_answer
        message.answer_document = fake_answer_document
        structure = DocumentStructure(
            kind="txt",
            blocks=[
                DocumentBlock(id="block_1", kind="paragraph", text=EN_BODY, translatable=True),
            ],
            chars=len(EN_BODY),
        )
        await _translate_and_send(
            message,
            state,
            structure=structure,
            source_language="en",
            target_language="ru",
            interface_language="en",
            extension=".txt",
            size=100,
        )
        assert await state.get_state() == TranslationStates.waiting_for_document.state

    asyncio.run(run())
    assert sent == []
    assert get_text("error_document_translation_incomplete", "en") in answers


def test_typed_translation_handler_still_accepts_text(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_user_language(user_id: int) -> str:
        return "en"

    async def fake_translate_text(text: str, source: str, target: str, **kwargs: Any) -> str:
        return "translated"

    monkeypatch.setattr("app.bot.handlers.translation.get_user_language", fake_user_language)
    monkeypatch.setattr("app.bot.handlers.translation.get_settings", _fake_settings)
    monkeypatch.setattr("app.bot.handlers.translation.translate_text", fake_translate_text)

    captured: list[str] = []

    async def fake_answer(self: Message, text: str | None = None, **kwargs: Any) -> MagicMock:
        captured.append(text or "")
        return MagicMock()

    monkeypatch.setattr(Message, "answer", fake_answer)

    async def run() -> None:
        state = _state()
        await state.set_state(TranslationStates.waiting_for_text)
        await state.update_data(
            source_language="en",
            target_language="ru",
            translation_mode=MODE_TYPED,
        )
        message = Message(
            message_id=3,
            date=datetime.now(timezone.utc),
            chat=_chat(),
            from_user=_user(),
            text="Hello from the typed translation path.",
        )
        await on_waiting_text(message, state)

    asyncio.run(run())
    assert any("translated" in text for text in captured)


def test_document_blocks_are_not_kept_after_clear() -> None:
    async def run() -> None:
        state = _state()
        await save_last_document_structure(
            state,
            blocks_to_dicts(
                [DocumentBlock(id="block_1", kind="paragraph", text="x", translatable=True)]
            ),
            kind="txt",
            language="en",
            source_language="en",
            target_language="it",
        )
        assert (await state.get_data())[LAST_DOCUMENT_BLOCKS_KEY]
        await clear_scenario(state)
        assert await get_last_document_structure(state) == (None, None, None)

    asyncio.run(run())


def test_legacy_doc_rejected_before_download(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    answers: list[str] = []
    downloaded: list[str] = []

    async def fake_user_language(user_id: int) -> str:
        return "ru"

    monkeypatch.setattr(
        "app.bot.handlers.document_translation.get_user_language",
        fake_user_language,
    )
    monkeypatch.setattr("app.bot.handlers.document_translation.get_settings", _fake_settings)

    async def fake_answer(self: Message, text: str | None = None, **kwargs: Any) -> MagicMock:
        answers.append(text or "")
        return MagicMock()

    monkeypatch.setattr(Message, "answer", fake_answer)

    async def run() -> None:
        bot = Bot(token="123456:TEST")

        async def fake_get_file(file_id: str) -> File:
            downloaded.append("get_file")
            raise AssertionError("legacy .doc must not be downloaded")

        async def fake_download_file(*args: Any, **kwargs: Any) -> None:
            downloaded.append("download_file")
            raise AssertionError("legacy .doc must not be downloaded")

        monkeypatch.setattr(bot, "get_file", fake_get_file)
        monkeypatch.setattr(bot, "download_file", fake_download_file)
        try:
            state = _state()
            await state.set_state(TranslationStates.waiting_for_document)
            await state.update_data(source_language="ru", target_language="en")
            with caplog.at_level("WARNING"):
                await on_waiting_translation_document(
                    _document_message("letter.doc", "application/msword", file_size=155136),
                    state,
                    bot,
                )
            assert await state.get_state() == TranslationStates.waiting_for_document.state
        finally:
            await bot.session.close()

    asyncio.run(run())
    assert downloaded == []
    assert get_text("error_legacy_word_doc", "ru") in answers
    assert "error_type=unsupported_format" in caplog.text
    assert "extension=.doc" in caplog.text
    assert "download_failed" not in caplog.text
