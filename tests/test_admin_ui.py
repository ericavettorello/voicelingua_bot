"""Administrative Telegram handlers with mocked sends and no external calls."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.types import Chat, Message, User

from app.bot.handlers.admin import (
    on_admin_callback,
    on_admin_command,
    on_myid,
    reset_admin_rate_limits,
)
from app.bot.keyboards.admin import AdminCallback, admin_menu_keyboard
from app.database.repository import UserExportRow, UserStatistics
from app.locales.translator import get_text

ADMIN_ID = 101
OTHER_ID = 202


def _user(user_id: int) -> User:
    return User(id=user_id, is_bot=False, first_name="Test")


def _message(
    *,
    user_id: int = ADMIN_ID,
    chat_type: str = "private",
    text: str = "/admin",
) -> Message:
    return Message(
        message_id=1,
        date=datetime.now(timezone.utc),
        chat=Chat(id=1, type=chat_type),
        from_user=_user(user_id),
        text=text,
    )


def _callback(
    action: str,
    *,
    user_id: int = ADMIN_ID,
    chat_type: str = "private",
) -> MagicMock:
    callback = MagicMock()
    callback.from_user = _user(user_id)
    callback.message = _message(
        user_id=user_id,
        chat_type=chat_type,
        text="admin menu",
    )
    callback.answer = AsyncMock()
    callback.data = AdminCallback(action=action).pack()
    return callback


def _settings(
    *,
    admins: set[int] | None = None,
    log_dir: Path | str = "logs",
) -> SimpleNamespace:
    return SimpleNamespace(
        admin_telegram_ids={ADMIN_ID} if admins is None else admins,
        telegram_bot_token="test-bot-token-not-real",
        openai_api_key="test-openai-key-not-real",
        log_dir=str(log_dir),
        log_file="voicelingua.log",
    )


def _patch_common(
    monkeypatch: pytest.MonkeyPatch,
    *,
    settings: SimpleNamespace | None = None,
    language: str = "en",
) -> list[tuple[str | None, dict[str, Any]]]:
    captured: list[tuple[str | None, dict[str, Any]]] = []

    async def fake_language(user_id: int) -> str:
        return language

    async def fake_answer(
        self: Message,
        text: str | None = None,
        **kwargs: Any,
    ) -> MagicMock:
        captured.append((text, kwargs))
        status = MagicMock()
        status.delete = AsyncMock()
        return status

    async def fake_edit_text(
        self: Message,
        text: str,
        **kwargs: Any,
    ) -> MagicMock:
        captured.append((text, kwargs))
        return MagicMock()

    monkeypatch.setattr("app.bot.handlers.admin._interface_language", fake_language)
    monkeypatch.setattr(
        "app.bot.handlers.admin.get_settings",
        lambda: settings or _settings(),
    )
    monkeypatch.setattr(Message, "answer", fake_answer)
    monkeypatch.setattr(Message, "edit_text", fake_edit_text)
    return captured


def test_admin_command_for_authorized_private_admin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _patch_common(monkeypatch, language="ru")
    asyncio.run(on_admin_command(_message()))
    assert captured[0][0] == get_text("admin_panel", "ru")
    markup = captured[0][1]["reply_markup"]
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert labels == [
        get_text("btn_admin_statistics", "ru"),
        get_text("btn_admin_clients_csv", "ru"),
        get_text("btn_admin_current_log", "ru"),
        get_text("btn_admin_logs_zip", "ru"),
        get_text("btn_admin_close", "ru"),
    ]


def test_admin_command_denied_for_ordinary_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _patch_common(monkeypatch)
    asyncio.run(on_admin_command(_message(user_id=OTHER_ID)))
    assert [text for text, _ in captured] == [get_text("admin_access_denied", "en")]
    assert all("reply_markup" not in kwargs for _, kwargs in captured)


def test_admin_disabled_when_list_is_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _patch_common(monkeypatch, settings=_settings(admins=set()))
    asyncio.run(on_admin_command(_message()))
    assert [text for text, _ in captured] == [get_text("admin_disabled", "en")]


def test_admin_is_denied_in_group_even_for_configured_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _patch_common(monkeypatch)
    asyncio.run(on_admin_command(_message(chat_type="group")))
    assert [text for text, _ in captured] == [get_text("admin_access_denied", "en")]


@pytest.mark.parametrize(
    "action",
    ["stats", "clients_csv", "current_log", "logs_zip", "close"],
)
def test_every_admin_callback_rechecks_access(
    monkeypatch: pytest.MonkeyPatch,
    action: str,
) -> None:
    captured = _patch_common(monkeypatch)
    callback = _callback(action, user_id=OTHER_ID)
    stats = AsyncMock(side_effect=AssertionError("must not run"))
    clients = AsyncMock(side_effect=AssertionError("must not run"))
    current = AsyncMock(side_effect=AssertionError("must not run"))
    archive = AsyncMock(side_effect=AssertionError("must not run"))
    monkeypatch.setattr("app.bot.handlers.admin._show_statistics", stats)
    monkeypatch.setattr("app.bot.handlers.admin._export_clients", clients)
    monkeypatch.setattr("app.bot.handlers.admin._export_current_log", current)
    monkeypatch.setattr("app.bot.handlers.admin._export_logs_zip", archive)
    asyncio.run(on_admin_callback(callback, AdminCallback(action=action)))
    callback.answer.assert_awaited_once()
    assert get_text("admin_access_denied", "en") in [text for text, _ in captured]
    stats.assert_not_awaited()
    clients.assert_not_awaited()
    current.assert_not_awaited()
    archive.assert_not_awaited()


def test_admin_callback_denied_in_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _patch_common(monkeypatch)
    callback = _callback("clients_csv", chat_type="group")
    asyncio.run(on_admin_callback(callback, AdminCallback(action="clients_csv")))
    callback.answer.assert_awaited_once()
    assert get_text("admin_access_denied", "en") in [text for text, _ in captured]


def test_myid_returns_only_own_id_in_private_chat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _patch_common(monkeypatch)
    asyncio.run(on_myid(_message(user_id=OTHER_ID, text="/myid")))
    assert captured == [(str(OTHER_ID), {})]


def test_myid_does_not_reply_in_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _patch_common(monkeypatch)
    asyncio.run(on_myid(_message(chat_type="group", text="/myid")))
    assert captured == []


def test_statistics_callback_uses_aggregate_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _patch_common(monkeypatch, language="it")
    now = datetime(2026, 8, 25, tzinfo=timezone.utc)
    monkeypatch.setattr(
        "app.bot.handlers.admin.get_user_statistics",
        AsyncMock(
            return_value=UserStatistics(
                total_users=12,
                new_today=1,
                new_last_7_days=3,
                new_last_30_days=8,
                language_ru=4,
                language_en=5,
                language_it=3,
                first_user_at=now,
                last_user_at=now,
            )
        ),
    )
    callback = _callback("stats")
    asyncio.run(on_admin_callback(callback, AdminCallback(action="stats")))
    callback.answer.assert_awaited_once()
    body = "\n".join(text or "" for text, _ in captured)
    assert "12" in body
    assert get_text("admin_panel", "it") not in body
    assert "telegram_id" not in body
    assert "username" not in body


def test_clients_csv_sent_protected_and_temp_removed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset_admin_rate_limits()
    captured = _patch_common(monkeypatch)
    now = datetime(2026, 8, 25, tzinfo=timezone.utc)
    monkeypatch.setattr(
        "app.bot.handlers.admin.list_users_for_export",
        AsyncMock(
            return_value=[
                UserExportRow(OTHER_ID, "en", now, now),
                UserExportRow(ADMIN_ID, "ru", now, now),
            ]
        ),
    )
    sent: dict[str, Any] = {}

    async def fake_send(
        self: Message,
        document: Any,
        **kwargs: Any,
    ) -> MagicMock:
        sent["path"] = Path(document.path)
        sent["bytes"] = sent["path"].read_bytes()
        sent["kwargs"] = kwargs
        return MagicMock()

    monkeypatch.setattr(Message, "answer_document", fake_send)
    callback = _callback("clients_csv")
    asyncio.run(on_admin_callback(callback, AdminCallback(action="clients_csv")))
    assert sent["bytes"].startswith(b"\xef\xbb\xbf")
    assert sent["kwargs"]["protect_content"] is True
    assert not sent["path"].exists()


def test_clients_csv_temp_removed_after_send_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset_admin_rate_limits()
    captured = _patch_common(monkeypatch)
    monkeypatch.setattr(
        "app.bot.handlers.admin.list_users_for_export",
        AsyncMock(return_value=[]),
    )
    paths: list[Path] = []

    async def fail_send(
        self: Message,
        document: Any,
        **kwargs: Any,
    ) -> None:
        paths.append(Path(document.path))
        raise RuntimeError("mock send failure")

    monkeypatch.setattr(Message, "answer_document", fail_send)
    callback = _callback("clients_csv")
    asyncio.run(on_admin_callback(callback, AdminCallback(action="clients_csv")))
    assert paths and all(not path.exists() for path in paths)
    assert get_text("admin_send_error", "en") in [text for text, _ in captured]


def test_current_log_sends_redacted_snapshot_not_original(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset_admin_rate_limits()
    logs = tmp_path / "logs"
    logs.mkdir()
    original = logs / "voicelingua.log"
    original_text = "token=private-test-value\nnormal\n"
    original.write_text(original_text, encoding="utf-8")
    _patch_common(monkeypatch, settings=_settings(log_dir=logs))
    sent: dict[str, Any] = {}

    async def fake_send(
        self: Message,
        document: Any,
        **kwargs: Any,
    ) -> MagicMock:
        sent["path"] = Path(document.path)
        sent["text"] = sent["path"].read_text(encoding="utf-8")
        sent["protect"] = kwargs.get("protect_content")
        return MagicMock()

    monkeypatch.setattr(Message, "answer_document", fake_send)
    callback = _callback("current_log")
    asyncio.run(on_admin_callback(callback, AdminCallback(action="current_log")))
    assert sent["path"] != original
    assert "private-test-value" not in sent["text"]
    assert sent["protect"] is True
    assert not sent["path"].exists()
    assert original.read_text(encoding="utf-8") == original_text


def test_logs_zip_sends_only_logs_and_is_protected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset_admin_rate_limits()
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "voicelingua.log").write_text("current", encoding="utf-8")
    (logs / "voicelingua.log.1").write_text("old", encoding="utf-8")
    (logs / ".env").write_text("not included", encoding="utf-8")
    _patch_common(monkeypatch, settings=_settings(log_dir=logs))
    sent: dict[str, Any] = {}

    async def fake_send(
        self: Message,
        document: Any,
        **kwargs: Any,
    ) -> MagicMock:
        import zipfile

        sent["path"] = Path(document.path)
        with zipfile.ZipFile(sent["path"]) as archive:
            sent["names"] = archive.namelist()
        sent["protect"] = kwargs.get("protect_content")
        return MagicMock()

    monkeypatch.setattr(Message, "answer_document", fake_send)
    callback = _callback("logs_zip")
    asyncio.run(on_admin_callback(callback, AdminCallback(action="logs_zip")))
    assert sent["names"] == ["voicelingua.log", "voicelingua.log.1"]
    assert sent["protect"] is True
    assert not sent["path"].exists()


def test_export_rate_limit_is_per_admin_and_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset_admin_rate_limits()
    captured = _patch_common(monkeypatch)
    export = AsyncMock()
    monkeypatch.setattr("app.bot.handlers.admin._export_clients", export)
    callback = _callback("clients_csv")
    asyncio.run(on_admin_callback(callback, AdminCallback(action="clients_csv")))
    asyncio.run(on_admin_callback(callback, AdminCallback(action="clients_csv")))
    assert export.await_count == 1
    assert get_text("admin_retry_later", "en") in [text for text, _ in captured]


def test_admin_keyboard_callback_values_are_strict() -> None:
    keyboard = admin_menu_keyboard("en")
    packed = [button.callback_data for row in keyboard.inline_keyboard for button in row]
    assert packed == [
        "admin:stats",
        "admin:clients_csv",
        "admin:current_log",
        "admin:logs_zip",
        "admin:close",
    ]
    assert all(".." not in value and "/" not in value and "\\" not in value for value in packed)
