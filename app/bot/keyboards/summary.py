"""Inline keyboards for key-point extraction."""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.locales.translator import get_text
from app.services.translation_service import target_languages_for

TARGET_LABELS = {
    "ru": "🇷🇺 Русский",
    "en": "🇬🇧 English",
    "it": "🇮🇹 Italiano",
}


class SummaryLanguageCallback(CallbackData, prefix="summary"):
    """Callback payload such as summary:language:ru."""

    kind: str
    code: str


class SummaryActionCallback(CallbackData, prefix="sact"):
    """Callback payload for summary actions."""

    action: str


class SummaryTranslateCallback(CallbackData, prefix="strans"):
    """Callback payload for translating key points without clashing with translate:."""

    source: str
    target: str


class SummaryWordCallback(CallbackData, prefix="summary_word"):
    """Callback payload for exporting current key points to Word."""

    action: str


def summary_language_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build the source-language keyboard for summaries."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🇷🇺 Русский",
                    callback_data=SummaryLanguageCallback(kind="language", code="ru").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text="🇬🇧 English",
                    callback_data=SummaryLanguageCallback(kind="language", code="en").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text="🇮🇹 Italiano",
                    callback_data=SummaryLanguageCallback(kind="language", code="it").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_cancel", interface_language),
                    callback_data=SummaryActionCallback(action="cancel").pack(),
                )
            ],
        ]
    )


def summary_source_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build the typed-text vs document source keyboard."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_summary_type_text", interface_language),
                    callback_data=SummaryActionCallback(action="type_text").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_summary_send_document", interface_language),
                    callback_data=SummaryActionCallback(action="send_document").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_cancel", interface_language),
                    callback_data=SummaryActionCallback(action="cancel").pack(),
                )
            ],
        ]
    )


def summary_cancel_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build a single localized cancel button."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_cancel", interface_language),
                    callback_data=SummaryActionCallback(action="cancel").pack(),
                )
            ]
        ]
    )


def summary_result_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build actions shown after a successful summary."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_translate_summary", interface_language),
                    callback_data=SummaryActionCallback(action="translate").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_summary_another", interface_language),
                    callback_data=SummaryActionCallback(action="another").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_result_main_menu", interface_language),
                    callback_data=SummaryActionCallback(action="main_menu").pack(),
                )
            ],
        ]
    )


def summary_word_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build localized Word export confirmation actions."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_summary_word_yes", interface_language),
                    callback_data=SummaryWordCallback(action="yes").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_summary_word_no", interface_language),
                    callback_data=SummaryWordCallback(action="no").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_result_main_menu", interface_language),
                    callback_data=SummaryActionCallback(action="main_menu").pack(),
                )
            ],
        ]
    )


def summary_word_retry_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Offer another export attempt without discarding stored key points."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_summary_word_retry", interface_language),
                    callback_data=SummaryWordCallback(action="yes").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_result_main_menu", interface_language),
                    callback_data=SummaryActionCallback(action="main_menu").pack(),
                )
            ],
        ]
    )


def document_summary_result_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build actions shown after a successful document summary."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text("btn_translate_summary", interface_language),
                    callback_data=SummaryActionCallback(action="translate").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_summary_another_document", interface_language),
                    callback_data=SummaryActionCallback(action="another_document").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=get_text("btn_result_main_menu", interface_language),
                    callback_data=SummaryActionCallback(action="main_menu").pack(),
                )
            ],
        ]
    )


def summary_target_keyboard(
    source_language: str,
    interface_language: str,
) -> InlineKeyboardMarkup:
    """Build two target-language buttons for translating key points."""
    buttons = [
        InlineKeyboardButton(
            text=TARGET_LABELS[target],
            callback_data=SummaryTranslateCallback(
                source=source_language,
                target=target,
            ).pack(),
        )
        for target in target_languages_for(source_language)
    ]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            buttons,
            [
                InlineKeyboardButton(
                    text=get_text("btn_cancel", interface_language),
                    callback_data=SummaryActionCallback(action="cancel").pack(),
                )
            ],
        ]
    )
