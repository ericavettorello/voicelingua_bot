"""Application logging: rotating files, operation ids, and secret redaction."""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Iterable, Sequence
from contextvars import ContextVar, Token
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TextIO
from uuid import uuid4

ALLOWED_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_LOG_DIR = "logs"
DEFAULT_LOG_FILE = "voicelingua.log"
DEFAULT_LOG_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_LOG_BACKUP_COUNT = 5
SYSTEM_OPERATION_ID = "op=system"
_HANDLER_MARK = "_voicelingua_handler"
_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(funcName)s | %(operation_id)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_operation_id: ContextVar[str] = ContextVar("operation_id", default=SYSTEM_OPERATION_ID)
_secret_values: tuple[str, ...] = ()

_BEARER_PATTERN = re.compile(r"(?i)(authorization:\s*bearer\s+)\S+")
_OPENAI_KEY_PATTERN = re.compile(r"sk-[A-Za-z0-9_-]{10,}")
_TELEGRAM_TOKEN_PATTERN = re.compile(r"\b\d{8,12}:[A-Za-z0-9_-]{30,}\b")

logger = logging.getLogger(__name__)


def new_operation_id() -> str:
    """Return a short opaque operation id that is not a Telegram identifier."""
    return f"op={uuid4().hex[:8]}"


def get_operation_id() -> str:
    """Return the current operation id, or op=system when none is bound."""
    value = _operation_id.get()
    if not value:
        return SYSTEM_OPERATION_ID
    if value.startswith("op="):
        return value
    return f"op={value}"


def bind_operation_id(operation_id: str | None = None) -> Token[str]:
    """Bind an operation id to the current async context and return the reset token."""
    value = operation_id or new_operation_id()
    if not value.startswith("op="):
        value = f"op={value}"
    return _operation_id.set(value)


def reset_operation_id(token: Token[str]) -> None:
    """Restore the previous operation id."""
    _operation_id.reset(token)


def resolve_log_level(value: object) -> tuple[str, bool]:
    """Return a valid log level and whether the input was invalid."""
    if value is None:
        return DEFAULT_LOG_LEVEL, False
    text = str(value).strip().upper()
    if not text:
        return DEFAULT_LOG_LEVEL, False
    if text in ALLOWED_LOG_LEVELS:
        return text, False
    return DEFAULT_LOG_LEVEL, True


def describe_exception(exc: BaseException) -> str:
    """Return safe technical fields from an exception without payload or secrets."""
    parts = [f"error_type={type(exc).__name__}"]
    status = getattr(exc, "status_code", None)
    if status is not None:
        parts.append(f"http_status={status}")
    request_id = getattr(exc, "request_id", None)
    if isinstance(request_id, str) and request_id and " " not in request_id:
        parts.append(f"request_id={request_id}")
    return " ".join(parts)


def redact_secrets(text: str, extra_secrets: Sequence[str] = ()) -> str:
    """Replace known secret patterns and configured secret values with [REDACTED]."""
    if not text:
        return text
    redacted = text
    secrets = [item for item in (*_secret_values, *extra_secrets) if item and len(item) >= 8]
    secrets.sort(key=len, reverse=True)
    for secret in secrets:
        redacted = redacted.replace(secret, "[REDACTED]")
    redacted = _BEARER_PATTERN.sub(r"\1[REDACTED]", redacted)
    redacted = _OPENAI_KEY_PATTERN.sub("[REDACTED]", redacted)
    redacted = _TELEGRAM_TOKEN_PATTERN.sub("[REDACTED]", redacted)
    return redacted


class SecretRedactFilter(logging.Filter):
    """Strip secrets from log messages before they reach any handler."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        record.msg = redact_secrets(message)
        record.args = ()
        if record.exc_text:
            record.exc_text = redact_secrets(record.exc_text)
        return True


class OperationIdFilter(logging.Filter):
    """Attach the current operation id so the formatter never misses the field."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.operation_id = get_operation_id()
        return True


class SafeFormatter(logging.Formatter):
    """Plain UTF-8 formatter without ANSI colors, with secret redaction."""

    def format(self, record: logging.LogRecord) -> str:
        if not hasattr(record, "operation_id"):
            record.operation_id = get_operation_id()
        formatted = super().format(record)
        return redact_secrets(formatted)

    def formatException(self, ei: tuple) -> str:
        return redact_secrets(super().formatException(ei))


def _mark_handler(handler: logging.Handler) -> logging.Handler:
    setattr(handler, _HANDLER_MARK, True)
    return handler


def _is_app_handler(handler: logging.Handler) -> bool:
    return bool(getattr(handler, _HANDLER_MARK, False))


def count_app_handlers(logger_obj: logging.Logger | None = None) -> int:
    """Return how many VoiceLingua handlers are attached to the logger."""
    target = logger_obj or logging.getLogger()
    return sum(1 for handler in target.handlers if _is_app_handler(handler))


def log_directory(log_dir: str | Path) -> Path:
    """Resolve the configured log directory and create it if needed."""
    path = Path(log_dir).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_file_path(log_dir: str | Path, log_file: str = DEFAULT_LOG_FILE) -> Path:
    """Return the main log file path inside the configured directory."""
    return log_directory(log_dir) / log_file


def list_log_files(log_dir: str | Path, log_file: str = DEFAULT_LOG_FILE) -> list[Path]:
    """Return the current log file and rotated backups, in predictable order."""
    directory = log_directory(log_dir)
    files: list[Path] = []
    current = directory / log_file
    if current.is_file():
        files.append(current)
    for index in range(1, 100):
        rotated = directory / f"{log_file}.{index}"
        if rotated.is_file():
            files.append(rotated)
            continue
        break
    return files


def _collect_secrets(secrets: Iterable[str] | None) -> tuple[str, ...]:
    values: list[str] = []
    for item in secrets or ():
        text = str(item).strip()
        if len(text) >= 8:
            values.append(text)
    return tuple(values)


def reset_logging() -> None:
    """Remove VoiceLingua handlers so tests can reconfigure logging."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if _is_app_handler(handler):
            handler.close()
            root.removeHandler(handler)


def setup_logging(
    *,
    log_dir: str | Path = DEFAULT_LOG_DIR,
    log_file: str = DEFAULT_LOG_FILE,
    log_level: object = DEFAULT_LOG_LEVEL,
    log_max_bytes: int = DEFAULT_LOG_MAX_BYTES,
    log_backup_count: int = DEFAULT_LOG_BACKUP_COUNT,
    log_to_console: bool = True,
    secrets: Iterable[str] | None = None,
    console_stream: TextIO | None = None,
    force: bool = False,
) -> Path:
    """Configure root logging once for console and a rotating UTF-8 file."""
    global _secret_values

    directory = log_directory(log_dir)
    path = directory / log_file
    root = logging.getLogger()
    if not force and count_app_handlers(root) > 0:
        return path

    if force:
        reset_logging()

    level_name, invalid_level = resolve_log_level(log_level)
    level = getattr(logging, level_name)
    _secret_values = _collect_secrets(secrets)

    formatter = SafeFormatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)
    filters: tuple[logging.Filter, ...] = (OperationIdFilter(), SecretRedactFilter())

    file_handler = RotatingFileHandler(
        path,
        maxBytes=max(int(log_max_bytes), 1),
        backupCount=max(int(log_backup_count), 0),
        encoding="utf-8",
        delay=True,
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(level)
    for log_filter in filters:
        file_handler.addFilter(log_filter)
    root.addHandler(_mark_handler(file_handler))

    if log_to_console:
        stream_handler = logging.StreamHandler(console_stream or sys.stderr)
        stream_handler.setFormatter(formatter)
        stream_handler.setLevel(level)
        for log_filter in filters:
            stream_handler.addFilter(log_filter)
        root.addHandler(_mark_handler(stream_handler))

    root.setLevel(level)
    for noisy in (
        "httpx",
        "httpcore",
        "httpx2",
        "httpcore2",
        "openai",
        "aiogram",
        "aiohttp",
        "asyncio",
    ):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    if invalid_level:
        logging.getLogger(__name__).warning("invalid LOG_LEVEL, using INFO")
    return path


def setup_logging_from_settings(settings: object, *, force: bool = False) -> Path:
    """Configure logging from a Settings-like object without logging secret values."""
    secrets = []
    token = getattr(settings, "telegram_bot_token", "")
    api_key = getattr(settings, "openai_api_key", "")
    if isinstance(token, str):
        secrets.append(token)
    if isinstance(api_key, str):
        secrets.append(api_key)
    return setup_logging(
        log_dir=getattr(settings, "log_dir", DEFAULT_LOG_DIR),
        log_file=getattr(settings, "log_file", DEFAULT_LOG_FILE),
        log_level=getattr(settings, "log_level", DEFAULT_LOG_LEVEL),
        log_max_bytes=getattr(settings, "log_max_bytes", DEFAULT_LOG_MAX_BYTES),
        log_backup_count=getattr(settings, "log_backup_count", DEFAULT_LOG_BACKUP_COUNT),
        log_to_console=getattr(settings, "log_to_console", True),
        secrets=secrets,
        force=force,
    )
