"""Lookup localized interface texts by key and language code."""

from __future__ import annotations

from app.locales import en, it, ru

SUPPORTED_LANGUAGES: frozenset[str] = frozenset({"ru", "en", "it"})

_LOCALES: dict[str, dict[str, str]] = {
    "ru": ru.TEXTS,
    "en": en.TEXTS,
    "it": it.TEXTS,
}


def is_supported_language(language: str) -> bool:
    """Return True if the language code is ru, en, or it."""
    return language in SUPPORTED_LANGUAGES


def get_text(key: str, language: str) -> str:
    """Return a localized string for the given key and language."""
    locale = _LOCALES.get(language, _LOCALES["en"])
    return locale[key]


def all_translations(key: str) -> frozenset[str]:
    """Return all translations of a key across supported languages."""
    return frozenset(locale[key] for locale in _LOCALES.values())
