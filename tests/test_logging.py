"""Tests for rotating file logging, secret redaction, and the global error handler."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from aiogram import Bot, Dispatcher, Router
from aiogram.types import Chat, Message, Update, User
from logging.handlers import RotatingFileHandler

from app.bot.handlers.errors import on_unexpected_update_error, register_error_handler
from app.bot.middlewares import register_middlewares
from app.locales.translator import get_text
from app.logging_config import (
    SYSTEM_OPERATION_ID,
    bind_operation_id,
    count_app_handlers,
    get_operation_id,
    list_log_files,
    log_directory,
    new_operation_id,
    reset_logging,
    resolve_log_level,
    setup_logging,
)
from app.services.translation_service import TranslationServiceError, translate_text


FAKE_TELEGRAM_TOKEN = "123456789:AA-FAKESECRET_k1l2m3n4o5p6q7r8s9t0"
FAKE_OPENAI_KEY = "sk-proj-examplekeyforredacttest0001"
USER_TEXT = "секретный текст пользователя для проверки журнала"


@pytest.fixture
def log_env(tmp_path: Path):
    console = StringIO()
    path = setup_logging(
        log_dir=tmp_path,
        log_file="voicelingua.log",
        log_level="INFO",
        log_max_bytes=1024 * 1024,
        log_backup_count=5,
        log_to_console=True,
        secrets=(FAKE_TELEGRAM_TOKEN, FAKE_OPENAI_KEY),
        console_stream=console,
        force=True,
    )
    yield tmp_path, path, console
    reset_logging()


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_resolve_invalid_log_level() -> None:
    level, invalid = resolve_log_level("verbose")
    assert level == "INFO"
    assert invalid is True
    assert resolve_log_level("DEBUG") == ("DEBUG", False)


def test_creates_log_dir_and_file(log_env: tuple[Path, Path, StringIO]) -> None:
    directory, path, _console = log_env
    logging.getLogger("app.tests").info("startup-check")
    assert directory.is_dir()
    assert path.is_file()
    assert path.name == "voicelingua.log"
    content = _read(path)
    assert "startup-check" in content
    assert "| INFO |" in content


def test_writes_error_and_traceback(log_env: tuple[Path, Path, StringIO]) -> None:
    _directory, path, console = log_env
    logger = logging.getLogger("app.tests")
    try:
        raise RuntimeError("synthetic-local-error")
    except RuntimeError:
        logger.exception("handled_failure")
    content = _read(path)
    assert "| ERROR |" in content
    assert "handled_failure" in content
    assert "Traceback (most recent call last)" in content
    assert "RuntimeError" in content
    assert "synthetic-local-error" in content
    assert "Traceback (most recent call last)" in console.getvalue()


def test_utf8_roundtrip(log_env: tuple[Path, Path, StringIO]) -> None:
    _directory, path, _console = log_env
    logging.getLogger("app.tests").info("Ошибка PDF: нечитаемый слой")
    content = _read(path)
    assert "Ошибка PDF" in content
    assert "нечитаемый слой" in content


def test_missing_operation_id_uses_system(log_env: tuple[Path, Path, StringIO]) -> None:
    _directory, path, _console = log_env
    assert get_operation_id() == SYSTEM_OPERATION_ID
    logging.getLogger("app.tests").info("no-op-bound")
    assert "op=system" in _read(path)


def test_operation_id_passes_between_async_functions(
    log_env: tuple[Path, Path, StringIO],
) -> None:
    _directory, path, _console = log_env
    operation_id = "op=a1b2c3d4"
    bind_operation_id(operation_id)

    async def inner() -> str:
        logging.getLogger("app.tests").info("inner-step")
        return get_operation_id()

    async def outer() -> str:
        logging.getLogger("app.tests").info("outer-step")
        return await inner()

    assert asyncio.run(outer()) == operation_id
    content = _read(path)
    assert content.count("op=a1b2c3d4") >= 2
    assert "outer-step" in content
    assert "inner-step" in content


def test_handlers_are_not_duplicated(tmp_path: Path) -> None:
    setup_logging(log_dir=tmp_path, log_to_console=False, force=True)
    first = count_app_handlers()
    setup_logging(log_dir=tmp_path, log_to_console=False, force=False)
    second = count_app_handlers()
    logging.getLogger("app.tests").info("once-only")
    assert first == second
    assert first >= 1
    assert _read(tmp_path / "voicelingua.log").count("once-only") == 1
    reset_logging()


def test_invalid_log_level_warns_and_uses_info(tmp_path: Path) -> None:
    path = setup_logging(
        log_dir=tmp_path,
        log_level="not-a-level",
        log_to_console=False,
        force=True,
    )
    logging.getLogger("app.tests").info("still-info")
    content = _read(path)
    assert "invalid LOG_LEVEL, using INFO" in content
    assert "still-info" in content
    assert "| INFO |" in content
    reset_logging()


def test_redacts_openai_key_telegram_token_and_bearer(
    log_env: tuple[Path, Path, StringIO],
) -> None:
    _directory, path, console = log_env
    logger = logging.getLogger("app.tests")
    logger.info("token=%s", FAKE_TELEGRAM_TOKEN)
    logger.info("key=%s", FAKE_OPENAI_KEY)
    logger.info("Authorization: Bearer %s", FAKE_OPENAI_KEY)
    logger.info("inline sk-abcdefghijklmnopqrstuvwxyz0123")
    content = _read(path) + console.getvalue()
    assert FAKE_TELEGRAM_TOKEN not in content
    assert FAKE_OPENAI_KEY not in content
    assert "sk-abcdefghijklmnopqrstuvwxyz0123" not in content
    assert "[REDACTED]" in content
    assert "Authorization: Bearer [REDACTED]" in content


def test_user_text_is_not_written_by_safe_logger(
    log_env: tuple[Path, Path, StringIO],
) -> None:
    _directory, path, _console = log_env
    logging.getLogger("app.tests").info(
        "scenario=summary action=begin language=ru chars=%s",
        len(USER_TEXT),
    )
    content = _read(path)
    assert USER_TEXT not in content
    assert "chars=%s" % len(USER_TEXT) in content or f"chars={len(USER_TEXT)}" in content


def test_survives_reconfigure(tmp_path: Path) -> None:
    setup_logging(log_dir=tmp_path, log_to_console=False, force=True)
    logging.getLogger("app.tests").info("first-run")
    reset_logging()
    setup_logging(log_dir=tmp_path, log_to_console=False, force=True)
    logging.getLogger("app.tests").info("second-run")
    content = _read(tmp_path / "voicelingua.log")
    assert "first-run" in content
    assert "second-run" in content
    reset_logging()


def test_rotation_and_backup_limit(tmp_path: Path) -> None:
    setup_logging(
        log_dir=tmp_path,
        log_file="voicelingua.log",
        log_max_bytes=200,
        log_backup_count=2,
        log_to_console=False,
        force=True,
    )
    logger = logging.getLogger("app.tests.rotation")
    handler = next(
        item
        for item in logging.getLogger().handlers
        if isinstance(item, RotatingFileHandler)
    )
    for index in range(40):
        logger.info("rotation-payload-%s-%s", index, "y" * 80)
        handler.flush()
    handler.flush()
    names = {item.name for item in tmp_path.glob("voicelingua.log*")}
    assert "voicelingua.log" in names
    assert "voicelingua.log.1" in names
    assert "voicelingua.log.2" in names
    assert "voicelingua.log.3" not in names
    listed = {item.name for item in list_log_files(tmp_path, "voicelingua.log")}
    assert listed == names
    reset_logging()


def test_log_directory_helper(tmp_path: Path) -> None:
    created = log_directory(tmp_path / "nested-logs")
    assert created.is_dir()


def test_openai_error_log_omits_request_body(
    log_env: tuple[Path, Path, StringIO],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _directory, path, _console = log_env

    class FakeClient:
        class responses:
            @staticmethod
            async def create(**kwargs: object) -> object:
                error = RuntimeError(USER_TEXT)
                error.status_code = 500  # type: ignore[attr-defined]
                error.request_id = "req_safe_id"  # type: ignore[attr-defined]
                raise error

    async def run() -> None:
        with pytest.raises(TranslationServiceError):
            await translate_text(
                USER_TEXT,
                "ru",
                "en",
                client=FakeClient(),  # type: ignore[arg-type]
                model="gpt-5.6-luna",
                max_chars=12000,
            )

    asyncio.run(run())
    content = _read(path)
    assert USER_TEXT not in content
    assert "error_type=RuntimeError" in content
    assert "http_status=500" in content
    assert "request_id=req_safe_id" in content


def test_document_error_omits_name_and_content(
    log_env: tuple[Path, Path, StringIO],
) -> None:
    from app.services.document_service import DocumentProcessingError, extract_pdf_text
    from app.services.document_service import DocumentLimits

    _directory, path, _console = log_env
    limits = DocumentLimits(
        max_size_bytes=10 * 1024 * 1024,
        max_pages=100,
        max_chars=100000,
        min_text_chars=40,
        chunk_chars=10000,
        max_chunks=20,
    )
    missing = Path("secret-client-report.pdf")
    with pytest.raises(DocumentProcessingError):
        extract_pdf_text(missing, limits)
    content = _read(path)
    assert "secret-client-report.pdf" not in content
    assert "error_type=" in content


def test_global_error_handler_logs_traceback_not_user_payload(
    log_env: tuple[Path, Path, StringIO],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _directory, path, _console = log_env
    answers: list[str] = []

    async def fake_language(user_id: int) -> str:
        return "en"

    monkeypatch.setattr(
        "app.bot.handlers.errors.get_user_language",
        fake_language,
    )

    router = Router(name="boom")

    @router.message()
    async def boom(message: Message) -> None:
        raise RuntimeError("synthetic-handler-failure")

    async def run() -> None:
        bot = Bot(token="123456:TEST")
        bot.send_message = AsyncMock(side_effect=lambda chat_id, text, **kwargs: answers.append(text))
        dispatcher = Dispatcher()
        register_middlewares(dispatcher)
        register_error_handler(dispatcher)
        dispatcher.include_router(router)
        try:
            message = Message(
                message_id=1,
                date=datetime.now(timezone.utc),
                chat=Chat(id=10, type="private"),
                from_user=User(id=11, is_bot=False, first_name="Hidden"),
                text=USER_TEXT,
            )
            await dispatcher.feed_update(bot, Update(update_id=77, message=message))
        finally:
            await bot.session.close()

    asyncio.run(run())
    content = _read(path)
    assert "unhandled_update_error" in content
    assert "RuntimeError" in content
    assert "Traceback (most recent call last)" in content
    assert "synthetic-handler-failure" in content
    assert USER_TEXT not in content
    assert "Hidden" not in content
    assert get_text("error_unexpected", "en") in answers
    assert all("Traceback" not in item for item in answers)


def test_error_handler_notify_failure_does_not_loop(
    log_env: tuple[Path, Path, StringIO],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _directory, path, _console = log_env

    async def fake_language(user_id: int) -> str:
        return "ru"

    monkeypatch.setattr(
        "app.bot.handlers.errors.get_user_language",
        fake_language,
    )

    async def run() -> None:
        bot = Bot(token="123456:TEST")
        bot.send_message = AsyncMock(side_effect=RuntimeError("send-failed"))
        event_update = Update(
            update_id=3,
            message=Message(
                message_id=2,
                date=datetime.now(timezone.utc),
                chat=Chat(id=20, type="private"),
                from_user=User(id=21, is_bot=False, first_name="Hidden"),
                text="/start",
            ),
        )
        from aiogram.types import ErrorEvent

        try:
            await on_unexpected_update_error(
                ErrorEvent(update=event_update, exception=ValueError("boom")),
                bot,
            )
        finally:
            await bot.session.close()

    asyncio.run(run())
    content = _read(path)
    assert "error_handler_notify_failed" in content
    assert content.count("unhandled_update_error") == 1
