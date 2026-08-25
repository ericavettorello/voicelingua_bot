"""Tests for language and main menu keyboards."""

from app.bot.keyboards.languages import language_keyboard
from app.bot.keyboards.main_menu import main_menu_keyboard
from app.locales.translator import get_text


def test_language_keyboard_labels() -> None:
    keyboard = language_keyboard()
    labels = [button.text for row in keyboard.inline_keyboard for button in row]
    assert labels == ["🇷🇺 Русский", "🇬🇧 English", "🇮🇹 Italiano"]


def test_main_menu_keyboard_ru_en_it() -> None:
    for language in ("ru", "en", "it"):
        keyboard = main_menu_keyboard(language)
        assert keyboard.resize_keyboard is True
        assert len(keyboard.keyboard) == 3
        assert keyboard.keyboard[0][0].text == get_text("btn_transcribe", language)
        assert keyboard.keyboard[1][0].text == get_text("btn_translate", language)
        assert keyboard.keyboard[1][1].text == get_text("btn_key_points", language)
        assert keyboard.keyboard[2][0].text == get_text("btn_change_language", language)
        assert keyboard.keyboard[2][1].text == get_text("btn_help", language)
