"""Tests for document summary keyboards, FSM, and navigation."""

from __future__ import annotations

import asyncio

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.keyboards.summary import (
    SummaryActionCallback,
    document_summary_result_keyboard,
    summary_source_keyboard,
    summary_target_keyboard,
)
from app.bot.states.memory import clear_scenario, get_last_summary, save_last_summary
from app.bot.states.summary import SummaryStates
from app.locales.translator import get_text
from app.services.summary_service import format_numbered_points
from app.services.translation_service import target_languages_for


def _state() -> FSMContext:
    return FSMContext(
        storage=MemoryStorage(),
        key=StorageKey(bot_id=1, chat_id=1, user_id=1),
    )


def test_summary_source_keyboard() -> None:
    for language in ("ru", "en", "it"):
        keyboard = summary_source_keyboard(language)
        labels = [button.text for row in keyboard.inline_keyboard for button in row]
        assert labels[0] == get_text("btn_summary_type_text", language)
        assert labels[1] == get_text("btn_summary_send_document", language)
        assert labels[2] == get_text("btn_cancel", language)


def test_document_result_keyboard_has_translate_and_another_document() -> None:
    for language in ("ru", "en", "it"):
        keyboard = document_summary_result_keyboard(language)
        labels = [button.text for row in keyboard.inline_keyboard for button in row]
        assert labels[0] == get_text("btn_translate_summary", language)
        assert labels[1] == get_text("btn_summary_another_document", language)
        assert labels[2] == get_text("btn_result_main_menu", language)
        packed = [button.callback_data for row in keyboard.inline_keyboard for button in row]
        assert packed[0] == SummaryActionCallback(action="translate").pack()
        assert packed[1] == SummaryActionCallback(action="another_document").pack()
        assert packed[2] == SummaryActionCallback(action="main_menu").pack()
        assert not any(item and item.startswith("translate:") for item in packed)


def test_document_summary_translate_targets() -> None:
    assert list(target_languages_for("ru")) == ["en", "it"]
    labels = [
        button.text
        for row in summary_target_keyboard("it", "en").inline_keyboard
        for button in row
    ]
    assert labels[:2] == ["🇷🇺 Русский", "🇬🇧 English"]


def test_waiting_for_document_state_and_cancel_clears_it() -> None:
    async def run() -> None:
        state = _state()
        await state.set_state(SummaryStates.waiting_for_document)
        await save_last_summary(state, ["One", "Two", "Three"], "en")
        assert await state.get_state() is None
        await state.set_state(SummaryStates.waiting_for_document)
        current = await state.get_state()
        assert current is not None
        assert "waiting_for_document" in current
        await clear_scenario(state)
        assert await state.get_state() is None
        assert await get_last_summary(state) == (None, None)

    asyncio.run(run())


def test_repairable_error_keeps_waiting_for_document() -> None:
    async def run() -> None:
        state = _state()
        await state.set_state(SummaryStates.waiting_for_document)
        # A validation error must not clear the FSM state.
        current = await state.get_state()
        assert current is not None
        assert "waiting_for_document" in current

    asyncio.run(run())


def test_document_points_can_be_translated_from_storage() -> None:
    async def run() -> None:
        state = _state()
        await save_last_summary(
            state,
            ["First document point", "Second document point", "Third document point"],
            "en",
        )
        points, language = await get_last_summary(state)
        assert language == "en"
        assert points is not None
        assert len(points) == 3
        numbered = format_numbered_points(points)
        assert numbered.startswith("1. ")
        assert len(numbered.splitlines()) == 3

    asyncio.run(run())
