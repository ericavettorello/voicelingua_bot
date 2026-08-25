"""Protected Telegram administration: statistics and explicit file exports."""

from __future__ import annotations

import logging
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from aiogram import Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, FSInputFile, Message

from app.bot.filters.admin import is_admin_request, is_private_chat
from app.bot.keyboards.admin import AdminCallback, admin_menu_keyboard
from app.config import Settings, get_settings
from app.database.repository import (
    UserStatistics,
    get_user_language,
    get_user_statistics,
    list_users_for_export,
)
from app.locales.translator import get_text
from app.services.admin_export_service import (
    AdminExportError,
    create_log_snapshot,
    create_logs_archive,
    write_clients_csv,
)

router = Router(name="admin")
logger = logging.getLogger(__name__)

_EXPORT_COOLDOWN_SECONDS = 10.0
_last_exports: dict[tuple[int, str], float] = {}


def reset_admin_rate_limits() -> None:
    """Clear in-memory cooldowns for tests and controlled restarts."""
    _last_exports.clear()


def _consume_export_slot(user_id: int, action: str, *, now: float | None = None) -> bool:
    current = time.monotonic() if now is None else now
    key = (user_id, action)
    previous = _last_exports.get(key)
    if previous is not None and current - previous < _EXPORT_COOLDOWN_SECONDS:
        return False
    _last_exports[key] = current
    return True


async def _interface_language(user_id: int) -> str:
    try:
        return await get_user_language(user_id) or "en"
    except Exception:
        logger.exception("scenario=admin action=language_read_error")
        return "en"


def _callback_chat(callback: CallbackQuery):
    return getattr(callback.message, "chat", None)


async def _authorize_callback(
    callback: CallbackQuery,
) -> tuple[Settings, str] | None:
    """Answer every callback and repeat the complete access check."""
    await callback.answer()
    settings = get_settings()
    language = await _interface_language(callback.from_user.id)
    if not settings.admin_telegram_ids:
        logger.warning("scenario=admin action=access_denied authorized=false")
        if isinstance(callback.message, Message):
            await callback.message.answer(get_text("admin_disabled", language))
        return None
    if not is_admin_request(
        callback.from_user,
        _callback_chat(callback),
        settings=settings,
    ):
        logger.warning("scenario=admin action=access_denied authorized=false")
        if isinstance(callback.message, Message):
            await callback.message.answer(get_text("admin_access_denied", language))
        return None
    if not isinstance(callback.message, Message):
        logger.warning("scenario=admin action=access_denied authorized=false")
        return None
    return settings, language


@router.message(Command("myid"))
async def on_myid(message: Message) -> None:
    """Return only the caller's own numeric ID, and only in a private chat."""
    if message.from_user is None or not is_private_chat(message.chat):
        logger.warning("scenario=admin action=myid_denied private_chat=false")
        return
    await message.answer(str(message.from_user.id))


@router.message(Command("admin"))
async def on_admin_command(message: Message) -> None:
    """Open the menu only after server-side ID and private-chat checks."""
    if message.from_user is None:
        return
    settings = get_settings()
    language = await _interface_language(message.from_user.id)
    if not settings.admin_telegram_ids:
        logger.warning("scenario=admin action=access_denied authorized=false")
        await message.answer(get_text("admin_disabled", language))
        return
    if not is_admin_request(message.from_user, message.chat, settings=settings):
        logger.warning("scenario=admin action=access_denied authorized=false")
        await message.answer(get_text("admin_access_denied", language))
        return
    logger.info("scenario=admin action=menu_opened authorized=true")
    await message.answer(
        get_text("admin_panel", language),
        reply_markup=admin_menu_keyboard(language),
    )


def _format_date(value: datetime | None) -> str:
    if value is None:
        return "—"
    return value.strftime("%Y-%m-%d %H:%M")


def _statistics_text(stats: UserStatistics, language: str) -> str:
    return get_text("admin_statistics", language).format(
        total=stats.total_users,
        today=stats.new_today,
        last_7=stats.new_last_7_days,
        last_30=stats.new_last_30_days,
        ru=stats.language_ru,
        en=stats.language_en,
        it=stats.language_it,
        first=_format_date(stats.first_user_at),
        last=_format_date(stats.last_user_at),
    )


async def _show_statistics(message: Message, language: str) -> None:
    try:
        stats = await get_user_statistics()
    except Exception:
        logger.exception(
            "scenario=admin action=error error_type=database_read_failed"
        )
        await message.answer(get_text("admin_database_error", language))
        return
    await message.answer(
        _statistics_text(stats, language),
        reply_markup=admin_menu_keyboard(language),
    )
    logger.info(
        "scenario=admin action=statistics_sent total=%s",
        stats.total_users,
    )


async def _remove_waiting_message(status: Message) -> None:
    with suppress(TelegramBadRequest):
        await status.delete()


def _timestamp() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M")


def _known_secrets(settings: Settings) -> tuple[str, ...]:
    return tuple(
        value
        for value in (settings.telegram_bot_token, settings.openai_api_key)
        if isinstance(value, str) and value
    )


async def _export_clients(
    message: Message,
    settings: Settings,
    language: str,
) -> None:
    del settings
    started = time.perf_counter()
    logger.info("scenario=admin action=clients_export_begin")
    status = await message.answer(get_text("admin_preparing_file", language))
    temporary: TemporaryDirectory[str] | None = None
    try:
        try:
            rows = await list_users_for_export()
        except Exception:
            logger.exception(
                "scenario=admin action=error error_type=database_read_failed"
            )
            await message.answer(get_text("admin_database_error", language))
            return
        temporary = TemporaryDirectory(prefix="voicelingua_admin_")
        filename = f"voicelingua_clients_{_timestamp()}.csv"
        path = Path(temporary.name) / filename
        try:
            rows_count = write_clients_csv(rows, path)
        except Exception:
            logger.exception(
                "scenario=admin action=error error_type=csv_creation_failed"
            )
            await message.answer(get_text("admin_csv_error", language))
            return
        size = path.stat().st_size
        caption_key = "admin_no_users" if rows_count == 0 else "admin_export_complete"
        try:
            await message.answer_document(
                FSInputFile(path, filename=filename),
                caption=get_text(caption_key, language),
                protect_content=True,
            )
        except Exception:
            logger.exception(
                "scenario=admin action=error error_type=telegram_send_failed"
            )
            await message.answer(get_text("admin_send_error", language))
            return
        logger.info(
            "scenario=admin action=clients_export_sent rows=%s size=%s duration_ms=%s",
            rows_count,
            size,
            int((time.perf_counter() - started) * 1000),
        )
    finally:
        if temporary is not None:
            temporary.cleanup()
        await _remove_waiting_message(status)
        logger.info(
            "scenario=admin action=temp_cleanup export_type=clients_csv success=true"
        )


def _export_error_text(code: str, language: str) -> str:
    mapping = {
        "log_not_found": "admin_log_not_found",
        "logs_not_found": "admin_logs_not_found",
        "file_too_large": "admin_file_too_large",
        "zip_creation_failed": "admin_zip_error",
        "invalid_log_path": "admin_log_error",
        "log_read_failed": "admin_log_error",
    }
    return get_text(mapping.get(code, "admin_retry_later"), language)


async def _export_current_log(
    message: Message,
    settings: Settings,
    language: str,
) -> None:
    started = time.perf_counter()
    logger.info("scenario=admin action=current_log_begin")
    status = await message.answer(get_text("admin_preparing_file", language))
    temporary: TemporaryDirectory[str] | None = None
    try:
        temporary = TemporaryDirectory(prefix="voicelingua_admin_")
        filename = f"voicelingua_current_log_{_timestamp()}.log"
        path = Path(temporary.name) / filename
        try:
            create_log_snapshot(
                log_dir=Path(settings.log_dir),
                log_file=settings.log_file,
                output_path=path,
                known_secrets=_known_secrets(settings),
            )
        except AdminExportError as exc:
            logger.warning(
                "scenario=admin action=error error_type=%s",
                exc.code,
            )
            await message.answer(_export_error_text(exc.code, language))
            return
        except Exception:
            logger.exception(
                "scenario=admin action=error error_type=log_read_failed"
            )
            await message.answer(get_text("admin_log_error", language))
            return
        size = path.stat().st_size
        try:
            await message.answer_document(
                FSInputFile(path, filename=filename),
                caption=get_text("admin_export_complete", language),
                protect_content=True,
            )
        except Exception:
            logger.exception(
                "scenario=admin action=error error_type=telegram_send_failed"
            )
            await message.answer(get_text("admin_send_error", language))
            return
        logger.info(
            "scenario=admin action=current_log_sent size=%s duration_ms=%s",
            size,
            int((time.perf_counter() - started) * 1000),
        )
    finally:
        if temporary is not None:
            temporary.cleanup()
        await _remove_waiting_message(status)
        logger.info(
            "scenario=admin action=temp_cleanup export_type=current_log success=true"
        )


async def _export_logs_zip(
    message: Message,
    settings: Settings,
    language: str,
) -> None:
    started = time.perf_counter()
    logger.info("scenario=admin action=logs_archive_begin")
    status = await message.answer(get_text("admin_preparing_file", language))
    temporary: TemporaryDirectory[str] | None = None
    try:
        temporary = TemporaryDirectory(prefix="voicelingua_admin_")
        filename = f"voicelingua_logs_{_timestamp()}.zip"
        path = Path(temporary.name) / filename
        try:
            result = create_logs_archive(
                log_dir=Path(settings.log_dir),
                log_file=settings.log_file,
                output_path=path,
                known_secrets=_known_secrets(settings),
            )
        except AdminExportError as exc:
            logger.warning(
                "scenario=admin action=error error_type=%s",
                exc.code,
            )
            await message.answer(_export_error_text(exc.code, language))
            return
        except Exception:
            logger.exception(
                "scenario=admin action=error error_type=zip_creation_failed"
            )
            await message.answer(get_text("admin_zip_error", language))
            return
        try:
            await message.answer_document(
                FSInputFile(result.path, filename=filename),
                caption=get_text("admin_export_complete", language),
                protect_content=True,
            )
        except Exception:
            logger.exception(
                "scenario=admin action=error error_type=telegram_send_failed"
            )
            await message.answer(get_text("admin_send_error", language))
            return
        logger.info(
            "scenario=admin action=logs_archive_sent files_count=%s size=%s "
            "duration_ms=%s",
            result.files_count,
            result.size,
            int((time.perf_counter() - started) * 1000),
        )
    finally:
        if temporary is not None:
            temporary.cleanup()
        await _remove_waiting_message(status)
        logger.info(
            "scenario=admin action=temp_cleanup export_type=logs_zip success=true"
        )


@router.callback_query(AdminCallback.filter())
async def on_admin_callback(
    callback: CallbackQuery,
    callback_data: AdminCallback,
) -> None:
    """Authorize again, then dispatch one strict administrative action."""
    authorized = await _authorize_callback(callback)
    if authorized is None or not isinstance(callback.message, Message):
        return
    settings, language = authorized
    action = callback_data.action
    if action == "close":
        with suppress(TelegramBadRequest):
            await callback.message.edit_text(get_text("admin_closed", language))
        return
    if action == "stats":
        await _show_statistics(callback.message, language)
        return
    if action not in {"clients_csv", "current_log", "logs_zip"}:
        logger.warning("scenario=admin action=access_denied authorized=false")
        await callback.message.answer(get_text("admin_access_denied", language))
        return
    if not _consume_export_slot(callback.from_user.id, action):
        logger.warning("scenario=admin action=rate_limited")
        await callback.message.answer(get_text("admin_retry_later", language))
        return
    if action == "clients_csv":
        await _export_clients(callback.message, settings, language)
    elif action == "current_log":
        await _export_current_log(callback.message, settings, language)
    else:
        await _export_logs_zip(callback.message, settings, language)
