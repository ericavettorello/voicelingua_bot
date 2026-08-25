"""Inline keyboard for interface language selection."""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


class LanguageCallback(CallbackData, prefix="lang"):
    """Callback payload for an interface language button."""

    code: str


def language_keyboard() -> InlineKeyboardMarkup:
    """Build the RU / EN / IT inline keyboard."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🇷🇺 Русский",
                    callback_data=LanguageCallback(code="ru").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text="🇬🇧 English",
                    callback_data=LanguageCallback(code="en").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text="🇮🇹 Italiano",
                    callback_data=LanguageCallback(code="it").pack(),
                )
            ],
        ]
    )
