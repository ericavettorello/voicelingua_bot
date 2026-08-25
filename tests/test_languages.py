"""Tests for allowed interface language codes."""

from app.locales.translator import SUPPORTED_LANGUAGES, is_supported_language


def test_supported_language_codes() -> None:
    assert SUPPORTED_LANGUAGES == frozenset({"ru", "en", "it"})


def test_is_supported_language() -> None:
    assert is_supported_language("ru") is True
    assert is_supported_language("en") is True
    assert is_supported_language("it") is True
    assert is_supported_language("fr") is False
    assert is_supported_language("RU") is False
    assert is_supported_language("") is False
