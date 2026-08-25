"""Application settings loaded from environment variables."""

from __future__ import annotations

import logging
from typing import Annotated

from dotenv import load_dotenv
from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

load_dotenv()

logger = logging.getLogger(__name__)

_TOKEN_MISSING_MESSAGE = (
    "TELEGRAM_BOT_TOKEN is not set. "
    "Add it to the .env file in the project root."
)
DEFAULT_DATABASE_URL = "sqlite+aiosqlite:///./voicelingua.db"
DEFAULT_TRANSCRIPTION_MODEL = "gpt-transcribe"
DEFAULT_TEXT_MODEL = "gpt-5.6-luna"
DEFAULT_MAX_AUDIO_SIZE_MB = 20
DEFAULT_OPENAI_TIMEOUT_SECONDS = 120.0
DEFAULT_MAX_TRANSLATION_CHARS = 12000
DEFAULT_MAX_SUMMARY_CHARS = 12000
DEFAULT_MIN_SUMMARY_CHARS = 40
DEFAULT_SUMMARY_MIN_POINTS = 3
DEFAULT_SUMMARY_MAX_POINTS = 7
DEFAULT_MAX_DOCUMENT_SIZE_MB = 10
DEFAULT_MAX_DOCUMENT_PAGES = 100
DEFAULT_MAX_DOCUMENT_CHARS = 100000
DEFAULT_DOCUMENT_CHUNK_CHARS = 10000
DEFAULT_MAX_DOCUMENT_CHUNKS = 20
DEFAULT_MIN_DOCUMENT_TEXT_CHARS = 40
DEFAULT_MAX_DOCUMENT_TRANSLATION_CHARS = 50000
DEFAULT_DOCUMENT_TRANSLATION_CHUNK_CHARS = 8000
DEFAULT_MAX_DOCUMENT_TRANSLATION_CHUNKS = 20
DEFAULT_DOCUMENT_TRANSLATION_TIMEOUT_SECONDS = 300.0
DEFAULT_DOCX_TRANSLATION_MAX_OUTPUT_TOKENS = 6000
DEFAULT_DOCX_TRANSLATION_BATCH_MAX_UNITS = 8
DEFAULT_DOCX_TRANSLATION_BATCH_MAX_CHARS = 4000
DEFAULT_DOCX_TRANSLATION_MAX_RETRIES = 2
DEFAULT_DOCX_TRANSLATION_REASONING_EFFORT = "low"
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_LOG_DIR = "logs"
DEFAULT_LOG_FILE = "voicelingua.log"
DEFAULT_LOG_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_LOG_BACKUP_COUNT = 5


class Settings(BaseSettings):
    """Runtime configuration for VoiceLingua Bot."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    telegram_bot_token: str = Field(default="")
    openai_api_key: str = Field(default="")
    admin_telegram_ids: Annotated[set[int], NoDecode] = Field(default_factory=set)
    openai_transcription_model: str = Field(default=DEFAULT_TRANSCRIPTION_MODEL)
    openai_text_model: str = Field(default=DEFAULT_TEXT_MODEL)
    max_audio_size_mb: int = Field(default=DEFAULT_MAX_AUDIO_SIZE_MB)
    openai_timeout_seconds: float = Field(default=DEFAULT_OPENAI_TIMEOUT_SECONDS)
    max_translation_chars: int = Field(default=DEFAULT_MAX_TRANSLATION_CHARS)
    max_summary_chars: int = Field(default=DEFAULT_MAX_SUMMARY_CHARS)
    min_summary_chars: int = Field(default=DEFAULT_MIN_SUMMARY_CHARS)
    summary_min_points: int = Field(default=DEFAULT_SUMMARY_MIN_POINTS)
    summary_max_points: int = Field(default=DEFAULT_SUMMARY_MAX_POINTS)
    max_document_size_mb: int = Field(default=DEFAULT_MAX_DOCUMENT_SIZE_MB)
    max_document_pages: int = Field(default=DEFAULT_MAX_DOCUMENT_PAGES)
    max_document_chars: int = Field(default=DEFAULT_MAX_DOCUMENT_CHARS)
    document_chunk_chars: int = Field(default=DEFAULT_DOCUMENT_CHUNK_CHARS)
    max_document_chunks: int = Field(default=DEFAULT_MAX_DOCUMENT_CHUNKS)
    min_document_text_chars: int = Field(default=DEFAULT_MIN_DOCUMENT_TEXT_CHARS)
    max_document_translation_chars: int = Field(
        default=DEFAULT_MAX_DOCUMENT_TRANSLATION_CHARS
    )
    document_translation_chunk_chars: int = Field(
        default=DEFAULT_DOCUMENT_TRANSLATION_CHUNK_CHARS
    )
    max_document_translation_chunks: int = Field(
        default=DEFAULT_MAX_DOCUMENT_TRANSLATION_CHUNKS
    )
    document_translation_timeout_seconds: float = Field(
        default=DEFAULT_DOCUMENT_TRANSLATION_TIMEOUT_SECONDS
    )
    docx_translation_max_output_tokens: int = Field(
        default=DEFAULT_DOCX_TRANSLATION_MAX_OUTPUT_TOKENS
    )
    docx_translation_batch_max_units: int = Field(
        default=DEFAULT_DOCX_TRANSLATION_BATCH_MAX_UNITS
    )
    docx_translation_batch_max_chars: int = Field(
        default=DEFAULT_DOCX_TRANSLATION_BATCH_MAX_CHARS
    )
    docx_translation_max_retries: int = Field(
        default=DEFAULT_DOCX_TRANSLATION_MAX_RETRIES
    )
    docx_translation_single_retry: bool = Field(default=True)
    docx_translation_reasoning_effort: str = Field(
        default=DEFAULT_DOCX_TRANSLATION_REASONING_EFFORT
    )
    database_url: str = Field(default=DEFAULT_DATABASE_URL)
    log_level: str = Field(default=DEFAULT_LOG_LEVEL)
    log_dir: str = Field(default=DEFAULT_LOG_DIR)
    log_file: str = Field(default=DEFAULT_LOG_FILE)
    log_max_bytes: int = Field(default=DEFAULT_LOG_MAX_BYTES)
    log_backup_count: int = Field(default=DEFAULT_LOG_BACKUP_COUNT)
    log_to_console: bool = Field(default=True)

    @field_validator("admin_telegram_ids", mode="before")
    @classmethod
    def parse_admin_telegram_ids(cls, value: object) -> set[int]:
        """Parse comma-separated positive IDs without logging their values."""
        if value is None:
            return set()
        if isinstance(value, str):
            raw_items = value.split(",") if value.strip() else []
        elif isinstance(value, (set, list, tuple)):
            raw_items = list(value)
        else:
            raw_items = [value]

        parsed: set[int] = set()
        invalid_count = 0
        for item in raw_items:
            text = str(item).strip()
            if not text:
                invalid_count += 1
                continue
            try:
                admin_id = int(text)
            except (TypeError, ValueError):
                invalid_count += 1
                continue
            if admin_id <= 0:
                invalid_count += 1
                continue
            parsed.add(admin_id)
        if invalid_count:
            logger.warning(
                "admin_config_invalid invalid_items_count=%s",
                invalid_count,
            )
        return parsed

    @field_validator("database_url", mode="before")
    @classmethod
    def use_default_database_url(cls, value: object) -> object:
        """Fall back to SQLite if DATABASE_URL is missing or empty."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return DEFAULT_DATABASE_URL
        return value

    @field_validator("openai_transcription_model", mode="before")
    @classmethod
    def use_default_transcription_model(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return DEFAULT_TRANSCRIPTION_MODEL
        return value

    @field_validator("max_audio_size_mb", mode="before")
    @classmethod
    def use_default_max_audio_size(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MAX_AUDIO_SIZE_MB
        return value

    @field_validator("openai_timeout_seconds", mode="before")
    @classmethod
    def use_default_openai_timeout(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_OPENAI_TIMEOUT_SECONDS
        return value

    @field_validator("openai_text_model", mode="before")
    @classmethod
    def use_default_text_model(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return DEFAULT_TEXT_MODEL
        return value

    @field_validator("max_translation_chars", mode="before")
    @classmethod
    def use_default_max_translation_chars(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MAX_TRANSLATION_CHARS
        return value

    @field_validator("max_summary_chars", mode="before")
    @classmethod
    def use_default_max_summary_chars(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MAX_SUMMARY_CHARS
        return value

    @field_validator("min_summary_chars", mode="before")
    @classmethod
    def use_default_min_summary_chars(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MIN_SUMMARY_CHARS
        return value

    @field_validator("summary_min_points", mode="before")
    @classmethod
    def use_default_summary_min_points(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_SUMMARY_MIN_POINTS
        return value

    @field_validator("summary_max_points", mode="before")
    @classmethod
    def use_default_summary_max_points(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_SUMMARY_MAX_POINTS
        return value

    @field_validator("max_document_size_mb", mode="before")
    @classmethod
    def use_default_max_document_size(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MAX_DOCUMENT_SIZE_MB
        return value

    @field_validator("max_document_pages", mode="before")
    @classmethod
    def use_default_max_document_pages(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MAX_DOCUMENT_PAGES
        return value

    @field_validator("max_document_chars", mode="before")
    @classmethod
    def use_default_max_document_chars(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MAX_DOCUMENT_CHARS
        return value

    @field_validator("document_chunk_chars", mode="before")
    @classmethod
    def use_default_document_chunk_chars(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_DOCUMENT_CHUNK_CHARS
        return value

    @field_validator("max_document_chunks", mode="before")
    @classmethod
    def use_default_max_document_chunks(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MAX_DOCUMENT_CHUNKS
        return value

    @field_validator("min_document_text_chars", mode="before")
    @classmethod
    def use_default_min_document_text_chars(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MIN_DOCUMENT_TEXT_CHARS
        return value

    @field_validator("max_document_translation_chars", mode="before")
    @classmethod
    def use_default_max_document_translation_chars(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MAX_DOCUMENT_TRANSLATION_CHARS
        return value

    @field_validator("document_translation_chunk_chars", mode="before")
    @classmethod
    def use_default_document_translation_chunk_chars(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_DOCUMENT_TRANSLATION_CHUNK_CHARS
        return value

    @field_validator("max_document_translation_chunks", mode="before")
    @classmethod
    def use_default_max_document_translation_chunks(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_MAX_DOCUMENT_TRANSLATION_CHUNKS
        return value

    @field_validator("document_translation_timeout_seconds", mode="before")
    @classmethod
    def use_default_document_translation_timeout(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_DOCUMENT_TRANSLATION_TIMEOUT_SECONDS
        return value

    @field_validator("docx_translation_max_output_tokens", mode="before")
    @classmethod
    def use_default_docx_max_output_tokens(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_DOCX_TRANSLATION_MAX_OUTPUT_TOKENS
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return DEFAULT_DOCX_TRANSLATION_MAX_OUTPUT_TOKENS
        if parsed < 1500:
            return DEFAULT_DOCX_TRANSLATION_MAX_OUTPUT_TOKENS
        return parsed

    @field_validator("docx_translation_batch_max_units", mode="before")
    @classmethod
    def use_default_docx_batch_max_units(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_DOCX_TRANSLATION_BATCH_MAX_UNITS
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return DEFAULT_DOCX_TRANSLATION_BATCH_MAX_UNITS
        if parsed < 1:
            return DEFAULT_DOCX_TRANSLATION_BATCH_MAX_UNITS
        return parsed

    @field_validator("docx_translation_batch_max_chars", mode="before")
    @classmethod
    def use_default_docx_batch_max_chars(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_DOCX_TRANSLATION_BATCH_MAX_CHARS
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return DEFAULT_DOCX_TRANSLATION_BATCH_MAX_CHARS
        if parsed < 1:
            return DEFAULT_DOCX_TRANSLATION_BATCH_MAX_CHARS
        return parsed

    @field_validator("docx_translation_max_retries", mode="before")
    @classmethod
    def use_default_docx_max_retries(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_DOCX_TRANSLATION_MAX_RETRIES
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return DEFAULT_DOCX_TRANSLATION_MAX_RETRIES
        if parsed < 0:
            return DEFAULT_DOCX_TRANSLATION_MAX_RETRIES
        return parsed

    @field_validator("docx_translation_single_retry", mode="before")
    @classmethod
    def use_default_docx_single_retry(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return True
        return value

    @field_validator("docx_translation_reasoning_effort", mode="before")
    @classmethod
    def use_default_docx_reasoning_effort(cls, value: object) -> object:
        allowed = {"none", "minimal", "low", "medium", "high"}
        if value is None or (isinstance(value, str) and not value.strip()):
            return DEFAULT_DOCX_TRANSLATION_REASONING_EFFORT
        text = str(value).strip().lower()
        if text not in allowed:
            return DEFAULT_DOCX_TRANSLATION_REASONING_EFFORT
        return text

    @field_validator("log_level", mode="before")
    @classmethod
    def use_default_log_level(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_LOG_LEVEL
        return str(value).strip().upper()

    @field_validator("log_dir", mode="before")
    @classmethod
    def use_default_log_dir(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return DEFAULT_LOG_DIR
        return value

    @field_validator("log_file", mode="before")
    @classmethod
    def use_default_log_file(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return DEFAULT_LOG_FILE
        return value

    @field_validator("log_max_bytes", mode="before")
    @classmethod
    def use_default_log_max_bytes(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_LOG_MAX_BYTES
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return DEFAULT_LOG_MAX_BYTES
        if parsed < 1:
            return DEFAULT_LOG_MAX_BYTES
        return parsed

    @field_validator("log_backup_count", mode="before")
    @classmethod
    def use_default_log_backup_count(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return DEFAULT_LOG_BACKUP_COUNT
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return DEFAULT_LOG_BACKUP_COUNT
        if parsed < 0:
            return DEFAULT_LOG_BACKUP_COUNT
        return parsed

    @field_validator("log_to_console", mode="before")
    @classmethod
    def use_default_log_to_console(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not str(value).strip()):
            return True
        return value

    @property
    def has_openai_api_key(self) -> bool:
        """Return True if an API key is configured. Never log the key itself."""
        return bool(self.openai_api_key.strip())


def get_settings() -> Settings:
    """Load settings and fail with a clear error if the bot token is missing."""
    try:
        settings = Settings()
    except ValidationError as exc:
        logger.critical(_TOKEN_MISSING_MESSAGE)
        raise SystemExit(1) from exc

    if not settings.telegram_bot_token.strip():
        logger.critical(_TOKEN_MISSING_MESSAGE)
        raise SystemExit(1)

    return settings
