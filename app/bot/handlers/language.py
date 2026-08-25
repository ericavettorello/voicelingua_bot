"""Handlers for interface language selection."""

from __future__ import annotations

import logging

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards.languages import LanguageCallback
from app.bot.keyboards.main_menu import main_menu_keyboard
from app.bot.states.memory import clear_scenario
from app.database.repository import set_user_language
from app.locales.translator import get_text, is_supported_language

router = Router(name="language")
logger = logging.getLogger(__name__)


@router.callback_query(LanguageCallback.filter())
async def on_language_selected(
    callback: CallbackQuery,
    callback_data: LanguageCallback,
    state: FSMContext,
) -> None:
    """Save the selected language and show the localized main menu."""
    language = callback_data.code
    if not is_supported_language(language):
        logger.warning("scenario=language action=unsupported")
        await callback.answer()
        return

    logger.info("scenario=language action=selected")

    await clear_scenario(state)
    await set_user_language(callback.from_user.id, language)
    await callback.answer()

    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            get_text("welcome", language),
            reply_markup=main_menu_keyboard(language),
        )
