"""Tests for transcription keyboards and message splitting."""

from aiogram import Dispatcher

from app.bot.handlers import register_handlers
from app.bot.handlers.admin import router as admin_router
from app.bot.handlers.document_summary import router as document_summary_router
from app.bot.handlers.document_translation import router as document_translation_router
from app.bot.handlers.menu import router as menu_router
from app.bot.handlers.start import router as start_router
from app.bot.handlers.summary import router as summary_router
from app.bot.handlers.transcription import router as transcription_router
from app.bot.handlers.translation import router as translation_router
from app.bot.keyboards.transcription import audio_language_keyboard
from app.locales.translator import get_text
from app.utils.message_splitter import TELEGRAM_MESSAGE_LIMIT, split_message


def test_audio_language_keyboard_ru_en_it() -> None:
    for language in ("ru", "en", "it"):
        keyboard = audio_language_keyboard(language)
        labels = [button.text for row in keyboard.inline_keyboard for button in row]
        assert labels[:3] == ["🇷🇺 Русский", "🇬🇧 English", "🇮🇹 Italiano"]
        assert labels[3] == get_text("btn_cancel", language)


def test_split_message_keeps_short_text() -> None:
    assert split_message("hello") == ["hello"]


def test_split_message_respects_limit_and_words() -> None:
    words = ["word"] * 1200
    text = " ".join(words)
    chunks = split_message(text, max_length=TELEGRAM_MESSAGE_LIMIT)
    assert all(len(chunk) <= TELEGRAM_MESSAGE_LIMIT for chunk in chunks)
    assert " ".join(chunks).split() == words
    assert all(not chunk.endswith(" wor") for chunk in chunks[:-1])


def test_transcription_router_is_registered_before_menu() -> None:
    dispatcher = Dispatcher()
    register_handlers(dispatcher)
    routers = dispatcher.sub_routers
    assert start_router in routers
    assert admin_router in routers
    assert transcription_router in routers
    assert menu_router in routers
    assert routers.index(start_router) < routers.index(admin_router)
    assert routers.index(admin_router) < routers.index(transcription_router)
    assert routers.index(transcription_router) < routers.index(document_translation_router)
    assert routers.index(document_translation_router) < routers.index(translation_router)
    assert routers.index(translation_router) < routers.index(document_summary_router)
    assert routers.index(document_summary_router) < routers.index(summary_router)
    assert routers.index(summary_router) < routers.index(menu_router)
