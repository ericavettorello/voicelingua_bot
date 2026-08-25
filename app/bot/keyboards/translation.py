"""Inline keyboards for the translation flow."""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.locales.translator import get_text
from app.services.translation_service import target_languages_for

DIRECTION_BUTTONS: tuple[tuple[str, str, str], ...] = (
    ("ru", "en", "🇷🇺 → 🇬🇧"),
    ("en", "ru", "🇬🇧 → 🇷🇺"),
    ("ru", "it", "🇷🇺 → 🇮🇹"),
    ("it", "ru", "🇮🇹 → 🇷🇺"),
    ("en", "it", "🇬🇧 → 🇮🇹"),
    ("it", "en", "🇮🇹 → 🇬🇧"),
)

TARGET_LABELS = {
    "ru": "🇷🇺 Русский",
    "en": "🇬🇧 English",
    "it": "🇮🇹 Italiano",
}


class TranslateDirectionCallback(CallbackData, prefix="translate"):
    """Callback payload for a translation direction: translate:ru:en."""

    source: str
    target: str


class TranslationActionCallback(CallbackData, prefix="taction"):
    """Callback payload for translation actions."""

    action: str


def translation_direction_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build the six-direction keyboard, two buttons per row, plus cancel."""
    rows: list[list[InlineKeyboardButton]] = []
    current_row: list[InlineKeyboardButton] = []
    for source, target, label in DIRECTION_BUTTONS:
        current_row.append(
            InlineKeyboardButton(
                text=label,
                callback_data=TranslateDirectionCallback(
                    source=source,
                    target=target,
                ).pack(),
            )
        )
        if len(current_row) == 2:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)
    rows.append(
        [
            InlineKeyboardButton(
                text=get_text("btn_cancel", interface_language),
                callback_data=TranslationActionCallback(action="cancel").pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def transcription_target_keyboard(
    source_language: str,
    interface_language: str,
) -> InlineKeyboardMarkup:
    """Build target-language buttons for translating a transcription."""
    targets = target_languages_for(source_language)
    buttons = [
        InlineKeyboardButton(
            text=TARGET_LABELS[target],
            callback_data=TranslateDirectionCallback(
                source=source_language,
                target=target,
            ).pack(),
        )
        for target in targets
    ]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            buttons,
            [
                InlineKeyboardButton(
                    text=get_text("btn_cancel", interface_language),
                    callback_data=TranslationActionCallback(action="cancel").pack(),
                )
            ],
        ]
    )


def translation_cancel_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build a single localized cancel button."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_cancel", interface_language),
                    callback_data=TranslationActionCallback(action="cancel").pack(),
                )
            ]
        ]
    )


def translation_result_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build actions shown after a successful typed translation."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_translate_another", interface_language),
                    callback_data=TranslationActionCallback(action="another").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_result_key_points", interface_language),
                    callback_data=TranslationActionCallback(action="key_points").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_result_main_menu", interface_language),
                    callback_data=TranslationActionCallback(action="main_menu").pack(),
                )
            ],
        ]
    )


def translation_source_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build the typed-text vs document source keyboard."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_translation_type_text", interface_language),
                    callback_data=TranslationActionCallback(action="type_text").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_translation_send_document", interface_language),
                    callback_data=TranslationActionCallback(action="send_document").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_cancel", interface_language),
                    callback_data=TranslationActionCallback(action="cancel").pack(),
                )
            ],
        ]
    )


def document_translation_result_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build actions shown after a successful document translation."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_translate_document_other", interface_language),
                    callback_data=TranslationActionCallback(action="translate_other").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_translation_another_document", interface_language),
                    callback_data=TranslationActionCallback(action="another_document").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_result_main_menu", interface_language),
                    callback_data=TranslationActionCallback(action="main_menu").pack(),
                )
            ],
        ]
    )


def confirm_document_language_keyboard(
    source_language: str,
    interface_language: str,
) -> InlineKeyboardMarkup:
    """Ask the user to confirm a weakly detected source language."""
    label = TARGET_LABELS[source_language]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_confirm_document_language", interface_language).format(
                        language=label
                    ),
                    callback_data=TranslationActionCallback(action="confirm_language").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_choose_correct_direction", interface_language),
                    callback_data=TranslationActionCallback(action="change_direction").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_cancel", interface_language),
                    callback_data=TranslationActionCallback(action="cancel").pack(),
                )
            ],
        ]
    )
