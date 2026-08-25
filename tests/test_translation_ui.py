"""Tests for translation keyboards, FSM memory, and message splitting."""

from __future__ import annotations

import asyncio

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.keyboards.translation import (
    TranslateDirectionCallback,
    transcription_target_keyboard,
    translation_direction_keyboard,
)
from app.bot.states.memory import (
    clear_scenario,
    get_last_transcription,
    save_last_transcription,
)
from app.locales.translator import get_text
from app.utils.message_splitter import TELEGRAM_MESSAGE_LIMIT, split_message


def test_direction_callback_format() -> None:
    assert TranslateDirectionCallback(source="ru", target="en").pack() == "translate:ru:en"
    assert TranslateDirectionCallback(source="en", target="ru").pack() == "translate:en:ru"
    assert TranslateDirectionCallback(source="ru", target="it").pack() == "translate:ru:it"
    assert TranslateDirectionCallback(source="it", target="ru").pack() == "translate:it:ru"
    assert TranslateDirectionCallback(source="en", target="it").pack() == "translate:en:it"
    assert TranslateDirectionCallback(source="it", target="en").pack() == "translate:it:en"


def test_translation_direction_keyboard_ru_en_it() -> None:
    expected_labels = [
        "🇷🇺 → 🇬🇧",
        "🇬🇧 → 🇷🇺",
        "🇷🇺 → 🇮🇹",
        "🇮🇹 → 🇷🇺",
        "🇬🇧 → 🇮🇹",
        "🇮🇹 → 🇬🇧",
    ]
    for language in ("ru", "en", "it"):
        keyboard = translation_direction_keyboard(language)
        labels = [button.text for row in keyboard.inline_keyboard for button in row]
        assert labels[:6] == expected_labels
        assert labels[6] == get_text("btn_cancel", language)
        assert [len(row) for row in keyboard.inline_keyboard[:3]] == [2, 2, 2]


def test_transcription_target_keyboard() -> None:
    keyboard_ru = transcription_target_keyboard("ru", "en")
    labels_ru = [button.text for row in keyboard_ru.inline_keyboard for button in row]
    assert labels_ru[:2] == ["🇬🇧 English", "🇮🇹 Italiano"]

    keyboard_en = transcription_target_keyboard("en", "ru")
    labels_en = [button.text for row in keyboard_en.inline_keyboard for button in row]
    assert labels_en[:2] == ["🇷🇺 Русский", "🇮🇹 Italiano"]

    keyboard_it = transcription_target_keyboard("it", "it")
    labels_it = [button.text for row in keyboard_it.inline_keyboard for button in row]
    assert labels_it[:2] == ["🇷🇺 Русский", "🇬🇧 English"]


def test_missing_last_transcription() -> None:
    async def run() -> None:
        storage = MemoryStorage()
        state = FSMContext(
            storage=storage,
            key=StorageKey(bot_id=1, chat_id=1, user_id=1),
        )
        text, language = await get_last_transcription(state)
        assert text is None
        assert language is None

    asyncio.run(run())


def test_temporary_transcription_storage_and_cancel_clears_it() -> None:
    async def run() -> None:
        storage = MemoryStorage()
        state = FSMContext(
            storage=storage,
            key=StorageKey(bot_id=1, chat_id=1, user_id=1),
        )
        await save_last_transcription(state, "sample", "ru")
        text, language = await get_last_transcription(state)
        assert language == "ru"
        assert isinstance(text, str)
        assert len(text) > 0
        await clear_scenario(state)
        text, language = await get_last_transcription(state)
        assert text is None
        assert language is None

    asyncio.run(run())


def test_long_translation_result_is_split() -> None:
    header = get_text("translation_header", "en")
    body = " ".join(["word"] * 1200)
    chunks = split_message(f"{header}\n\n{body}", max_length=TELEGRAM_MESSAGE_LIMIT)
    assert all(len(chunk) <= TELEGRAM_MESSAGE_LIMIT for chunk in chunks)
    assert len(chunks) > 1
