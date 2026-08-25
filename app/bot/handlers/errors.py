"""Centralized handler for unexpected Telegram update errors."""

from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramAPIError
from aiogram.types import ErrorEvent, Message, Update

from app.database.repository import get_user_language
from app.locales.translator import get_text
from app.logging_config import bind_operation_id, get_operation_id, new_operation_id

logger = logging.getLogger(__name__)


def _update_id(update: Update | None) -> int | None:
    if update is None:
        return None
    return getattr(update, "update_id", None)


def _event_kind(update: Update | None) -> str:
    if update is None:
        return "unknown"
    for name in (
        "message",
        "edited_message",
        "callback_query",
        "inline_query",
        "chosen_inline_result",
    ):
        if getattr(update, name, None) is not None:
            return name
    return type(update).__name__


def _chat_and_user(update: Update | None) -> tuple[int | None, int | None]:
    if update is None:
        return None, None
    message = update.message or update.edited_message
    if message is not None:
        user_id = message.from_user.id if message.from_user is not None else None
        return message.chat.id, user_id
    callback = update.callback_query
    if callback is not None:
        user_id = callback.from_user.id if callback.from_user is not None else None
        if isinstance(callback.message, Message):
            return callback.message.chat.id, user_id
        return None, user_id
    return None, None


async def on_unexpected_update_error(event: ErrorEvent, bot: Bot) -> None:
    """Log an unhandled update error and send a localized message when possible."""
    if get_operation_id() == "op=system":
        bind_operation_id(new_operation_id())

    update = event.update if isinstance(event.update, Update) else None
    exc = event.exception
    logger.exception(
        "unhandled_update_error error_type=%s event=%s update_id=%s",
        type(exc).__name__,
        _event_kind(update),
        _update_id(update),
    )

    if isinstance(exc, TelegramAPIError):
        return

    chat_id, user_id = _chat_and_user(update)
    if chat_id is None:
        return

    interface_language = "en"
    if user_id is not None:
        try:
            language = await get_user_language(user_id)
        except Exception:
            logger.exception("error_handler_language_lookup_failed")
            language = None
        if language:
            interface_language = language

    try:
        await bot.send_message(
            chat_id,
            get_text("error_unexpected", interface_language),
        )
    except Exception:
        logger.exception("error_handler_notify_failed")


def register_error_handler(dispatcher: Dispatcher) -> None:
    """Register the global aiogram error handler."""
    dispatcher.errors.register(on_unexpected_update_error)
    logger.debug("error_handler_registered")
