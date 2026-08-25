"""Telegram bot entry point."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Dispatcher
from aiogram.exceptions import TelegramNetworkError
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.handlers import register_handlers
from app.bot.middlewares import register_middlewares
from app.bot.telegram_network import create_bot, start_polling_with_retry
from app.config import Settings, get_settings
from app.database.session import close_database, init_database
from app.logging_config import setup_logging_from_settings

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    """Configure rotating file and console logging from application settings."""
    setup_logging_from_settings(Settings(), force=False)


def _log_safe_config(settings: Settings) -> None:
    logger.info(
        "config_loaded log_level=%s log_dir=%s log_file=%s log_max_bytes=%s "
        "log_backup_count=%s log_to_console=%s transcription_model=%s "
        "text_model=%s has_openai_key=%s db_dialect=%s",
        logging.getLevelName(logging.getLogger().level),
        settings.log_dir,
        settings.log_file,
        settings.log_max_bytes,
        settings.log_backup_count,
        settings.log_to_console,
        settings.openai_transcription_model,
        settings.openai_text_model,
        settings.has_openai_api_key,
        settings.database_url.split(":", 1)[0],
    )
    logger.info(
        "admin_access_enabled=%s admin_count=%s",
        bool(settings.admin_telegram_ids),
        len(settings.admin_telegram_ids),
    )


async def main() -> None:
    """Start the Telegram bot with long polling."""
    setup_logging()
    logger.info("bot_start")
    try:
        settings = get_settings()
    except SystemExit:
        logger.critical("bot_start_failed reason=missing_configuration")
        raise

    _log_safe_config(settings)

    try:
        await init_database(settings.database_url)
    except Exception:
        logger.critical("bot_start_failed reason=database_init", exc_info=True)
        raise SystemExit(1)

    bot = create_bot(settings.telegram_bot_token)
    dispatcher = Dispatcher(storage=MemoryStorage())
    register_middlewares(dispatcher)
    register_handlers(dispatcher)

    logger.info("polling_begin")
    try:
        await start_polling_with_retry(dispatcher, bot)
    except asyncio.CancelledError:
        logger.info("polling_stop reason=cancelled")
        raise
    except SystemExit:
        raise
    except TelegramNetworkError:
        logger.critical("polling_failed reason=telegram_unreachable")
        raise SystemExit(1)
    except Exception:
        logger.critical("polling_failed", exc_info=True)
        raise
    finally:
        await close_database()
        await bot.session.close()
        logger.info("bot_stop")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("bot_stop reason=interrupt")
