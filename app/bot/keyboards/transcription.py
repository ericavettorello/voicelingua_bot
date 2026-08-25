"""Inline keyboards for the transcription flow."""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.locales.translator import get_text


class AudioLanguageCallback(CallbackData, prefix="alang"):
    """Callback payload for the selected audio language."""

    code: str


class TranscriptionActionCallback(CallbackData, prefix="tact"):
    """Callback payload for transcription actions."""

    action: str


def audio_language_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build the audio language keyboard with a localized cancel button."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🇷🇺 Русский",
                    callback_data=AudioLanguageCallback(code="ru").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text="🇬🇧 English",
                    callback_data=AudioLanguageCallback(code="en").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text="🇮🇹 Italiano",
                    callback_data=AudioLanguageCallback(code="it").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_cancel", interface_language),
                    callback_data=TranscriptionActionCallback(action="cancel").pack(),
                )
            ],
        ]
    )


def transcription_cancel_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build a single localized cancel button."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_cancel", interface_language),
                    callback_data=TranscriptionActionCallback(action="cancel").pack(),
                )
            ]
        ]
    )


def transcription_result_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build stub action buttons shown after a successful transcription."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_result_key_points", interface_language),
                    callback_data=TranscriptionActionCallback(action="key_points").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_result_translate", interface_language),
                    callback_data=TranscriptionActionCallback(action="translate").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_result_new_audio", interface_language),
                    callback_data=TranscriptionActionCallback(action="new_audio").pack(),
                )
            ],
        ]
    )
