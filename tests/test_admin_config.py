"""Administrative configuration parsing without reading the working .env."""

from __future__ import annotations

import logging

from app.config import Settings


def _settings(value: str) -> Settings:
    return Settings(
        _env_file=None,
        telegram_bot_token="test-token-not-real",
        admin_telegram_ids=value,
    )


def test_parse_single_admin_id() -> None:
    assert _settings("101").admin_telegram_ids == {101}


def test_parse_multiple_admin_ids() -> None:
    assert _settings("101,202").admin_telegram_ids == {101, 202}


def test_parse_admin_ids_with_spaces_and_duplicates() -> None:
    assert _settings(" 101, 202 ,101 ").admin_telegram_ids == {101, 202}


def test_invalid_admin_id_is_ignored_safely(
    caplog,
) -> None:
    with caplog.at_level(logging.WARNING):
        settings = _settings("101,invalid,-4,0")
    assert settings.admin_telegram_ids == {101}
    assert "admin_config_invalid invalid_items_count=3" in caplog.text
    assert "invalid,-4" not in caplog.text


def test_empty_admin_list_disables_access() -> None:
    assert _settings("").admin_telegram_ids == set()
