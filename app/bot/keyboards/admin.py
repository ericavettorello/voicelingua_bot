"""Inline keyboard for protected administrative actions."""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.locales.translator import get_text


class AdminCallback(CallbackData, prefix="admin"):
    """Strict callback data containing only an administrative action."""

    action: str


def admin_menu_keyboard(interface_language: str) -> InlineKeyboardMarkup:
    """Build the localized administrative menu."""
    actions = (
        ("stats", "btn_admin_statistics"),
        ("clients_csv", "btn_admin_clients_csv"),
        ("current_log", "btn_admin_current_log"),
        ("logs_zip", "btn_admin_logs_zip"),
        ("close", "btn_admin_close"),
    )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=get_text(label_key, interface_language),
                    callback_data=AdminCallback(action=action).pack(),
                )
            ]
            for action, label_key in actions
        ]
    )
