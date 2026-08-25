"""Handler for the /start command."""

from __future__ import annotations

import logging

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.keyboards.languages import language_keyboard
from app.bot.keyboards.main_menu import main_menu_keyboard
from app.bot.states.memory import clear_scenario
from app.database.repository import get_user_language
from app.locales.translator import get_text

router = Router(name="start")
logger = logging.getLogger(__name__)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    """Ask for a language on first start, otherwise open the main menu."""
    if message.from_user is None:
        return

    logger.info("scenario=start action=command")
    await clear_scenario(state)

    language = await get_user_language(message.from_user.id)
    if language is None:
        logger.debug("scenario=start action=choose_language")
        await message.answer(
            get_text("choose_language", "en"),
            reply_markup=language_keyboard(),
        )
        return

    logger.debug("scenario=start action=main_menu")
    await message.answer(
        get_text("welcome", language),
        reply_markup=main_menu_keyboard(language),
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    """Clear the current scenario and return to the main menu."""
    if message.from_user is None:
        return

    logger.info("scenario=start action=cancel")
    await clear_scenario(state)
    language = await get_user_language(message.from_user.id)
    if language is None:
        await message.answer(
            get_text("choose_language", "en"),
            reply_markup=language_keyboard(),
        )
        return

    await message.answer(
        get_text("welcome", language),
        reply_markup=main_menu_keyboard(language),
    )
