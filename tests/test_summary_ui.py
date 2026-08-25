"""Tests for summary keyboards, FSM memory, and callbacks."""

from __future__ import annotations

import asyncio

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.keyboards.summary import (
    SummaryLanguageCallback,
    SummaryTranslateCallback,
    SummaryWordCallback,
    summary_language_keyboard,
    summary_target_keyboard,
    summary_word_keyboard,
)
from app.bot.states.memory import (
    clear_scenario,
    get_last_summary,
    get_stored_summary,
    get_last_transcription,
    get_last_translation,
    save_last_summary,
    save_last_transcription,
    save_last_translation,
)
from app.locales.translator import get_text
from app.services.summary_service import format_numbered_points
from app.utils.message_splitter import TELEGRAM_MESSAGE_LIMIT, split_message


def _state() -> FSMContext:
    return FSMContext(
        storage=MemoryStorage(),
        key=StorageKey(bot_id=1, chat_id=1, user_id=1),
    )


def test_summary_language_callback_format() -> None:
    assert SummaryLanguageCallback(kind="language", code="ru").pack() == "summary:language:ru"
    assert SummaryLanguageCallback(kind="language", code="en").pack() == "summary:language:en"
    assert SummaryLanguageCallback(kind="language", code="it").pack() == "summary:language:it"


def test_summary_translate_callback_does_not_use_translate_prefix() -> None:
    packed = SummaryTranslateCallback(source="ru", target="en").pack()
    assert packed == "strans:ru:en"
    assert not packed.startswith("translate:")


def test_summary_word_keyboard_is_localized() -> None:
    for language in ("ru", "en", "it"):
        keyboard = summary_word_keyboard(language)
        labels = [button.text for row in keyboard.inline_keyboard for button in row]
        callbacks = [
            button.callback_data
            for row in keyboard.inline_keyboard
            for button in row
        ]
        assert labels[0] == get_text("btn_summary_word_yes", language)
        assert labels[1] == get_text("btn_summary_word_no", language)
        assert callbacks[0] == SummaryWordCallback(action="yes").pack()
        assert callbacks[1] == SummaryWordCallback(action="no").pack()


def test_summary_language_keyboard_ru_en_it() -> None:
    for language in ("ru", "en", "it"):
        keyboard = summary_language_keyboard(language)
        labels = [button.text for row in keyboard.inline_keyboard for button in row]
        assert labels[:3] == ["🇷🇺 Русский", "🇬🇧 English", "🇮🇹 Italiano"]
        assert labels[3] == get_text("btn_cancel", language)


def test_summary_target_keyboard() -> None:
    labels_ru = [
        button.text
        for row in summary_target_keyboard("ru", "en").inline_keyboard
        for button in row
    ]
    assert labels_ru[:2] == ["🇬🇧 English", "🇮🇹 Italiano"]
    labels_en = [
        button.text
        for row in summary_target_keyboard("en", "ru").inline_keyboard
        for button in row
    ]
    assert labels_en[:2] == ["🇷🇺 Русский", "🇮🇹 Italiano"]
    labels_it = [
        button.text
        for row in summary_target_keyboard("it", "it").inline_keyboard
        for button in row
    ]
    assert labels_it[:2] == ["🇷🇺 Русский", "🇬🇧 English"]


def test_missing_temporary_texts() -> None:
    async def run() -> None:
        state = _state()
        assert await get_last_transcription(state) == (None, None)
        assert await get_last_translation(state) == (None, None)
        assert await get_last_summary(state) == (None, None)

    asyncio.run(run())


def test_summary_from_transcription_and_translation_storage() -> None:
    async def run() -> None:
        state = _state()
        await save_last_transcription(state, "sample audio text", "en")
        text, language = await get_last_transcription(state)
        assert language == "en"
        assert isinstance(text, str)
        await save_last_translation(state, "sample translated text", "it")
        translation, target = await get_last_translation(state)
        assert target == "it"
        assert isinstance(translation, str)
        await save_last_summary(state, ["One", "Two", "Three"], "it")
        points, summary_language = await get_last_summary(state)
        assert summary_language == "it"
        assert points == ["One", "Two", "Three"]

    asyncio.run(run())


def test_cancel_clears_temporary_summary_data() -> None:
    async def run() -> None:
        state = _state()
        await save_last_transcription(state, "sample audio text", "ru")
        await save_last_translation(state, "sample translated text", "en")
        await save_last_summary(state, ["One", "Two", "Three"], "en")
        await clear_scenario(state)
        assert await get_last_transcription(state) == (None, None)
        assert await get_last_translation(state) == (None, None)
        assert await get_last_summary(state) == (None, None)

    asyncio.run(run())


def test_summary_export_data_is_isolated_per_fsm_user() -> None:
    async def run() -> None:
        first = _state()
        second = FSMContext(
            storage=first.storage,
            key=StorageKey(bot_id=1, chat_id=1, user_id=2),
        )
        await save_last_summary(
            first,
            ["Private one", "Private two", "Private three"],
            "en",
            source_type="text",
        )
        assert await get_stored_summary(first) is not None
        assert await get_stored_summary(second) is None

    asyncio.run(run())


def test_long_summary_result_is_split() -> None:
    header = get_text("summary_header", "en")
    points = ["word " * 80 for _ in range(7)]
    chunks = split_message(
        f"{header}\n\n{format_numbered_points(points)}",
        max_length=TELEGRAM_MESSAGE_LIMIT,
    )
    assert all(len(chunk) <= TELEGRAM_MESSAGE_LIMIT for chunk in chunks)
