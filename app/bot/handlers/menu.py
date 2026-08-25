"""Handlers for the main menu buttons."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards.languages import language_keyboard
from app.database.repository import get_user_language
from app.locales.translator import all_translations, get_text

router = Router(name="menu")
logger = logging.getLogger(__name__)


async def _resolve_language(message: Message) -> str | None:
    """Return the saved language, or prompt the user to choose one."""
    if message.from_user is None:
        return None

    language = await get_user_language(message.from_user.id)
    if language is None:
        await message.answer(
            get_text("choose_language", "en"),
            reply_markup=language_keyboard(),
        )
        return None
    return language


@router.message(F.text.in_(all_translations("btn_change_language")))
async def on_change_language(message: Message) -> None:
    """Show the language selection keyboard again."""
    logger.info("scenario=language action=change")
    await message.answer(
        get_text("choose_language", "en"),
        reply_markup=language_keyboard(),
    )


@router.message(F.text.in_(all_translations("btn_help")))
async def on_help(message: Message) -> None:
    """Send the localized help text."""
    language = await _resolve_language(message)
    if language is None:
        return
    logger.info("scenario=start action=help")
    await message.answer(get_text("help", language))


@router.callback_query()
async def on_unknown_callback(callback: CallbackQuery) -> None:
    """Ignore unmatched callbacks after every feature router has been tried."""
    logger.warning("unknown_callback")
    await callback.answer()
