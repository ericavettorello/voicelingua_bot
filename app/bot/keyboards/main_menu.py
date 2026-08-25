"""Localized reply keyboard for the main menu."""

from __future__ import annotations

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from app.locales.translator import get_text


def main_menu_keyboard(language: str) -> ReplyKeyboardMarkup:
    """Build the main menu for the selected interface language."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=get_text("btn_transcribe", language))],
            [
                KeyboardButton(text=get_text("btn_translate", language)),
                KeyboardButton(text=get_text("btn_key_points", language)),
            ],
            [
                KeyboardButton(text=get_text("btn_change_language", language)),
                KeyboardButton(text=get_text("btn_help", language)),
            ],
        ],
        resize_keyboard=True,
    )
