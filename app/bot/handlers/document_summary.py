"""Handlers for extracting key points from uploaded documents."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.filters import BaseFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.handlers.summary import (
    ERROR_KEYS as SUMMARY_ERROR_KEYS,
    _error_text as _summary_error_text,
    _interface_language,
    _send_summary_result,
)
from app.bot.keyboards.summary import document_summary_result_keyboard
from app.bot.states.memory import save_last_summary
from app.bot.states.summary import SummaryStates
from app.config import get_settings
from app.locales.translator import get_text
from app.services.document_service import (
    KIND_TO_EXTENSION,
    DocumentLimits,
    DocumentProcessingError,
    detect_document_language,
    document_workdir,
    exceeds_document_size,
    extract_text,
    is_legacy_word_doc,
    unique_document_path,
    validate_document,
)
from app.services.summary_service import SummaryServiceError, create_document_summary

router = Router(name="document_summary")
logger = logging.getLogger(__name__)


class HasTelegramDocument(BaseFilter):
    """Match only messages that actually contain a Telegram document payload."""

    async def __call__(self, message: Message) -> bool:
        return message.document is not None


def _document_meta(message: Message) -> dict[str, object]:
    document = message.document
    filename = document.file_name if document is not None else None
    suffix = Path(filename).suffix.lower() if filename else ""
    return {
        "content_type": getattr(message, "content_type", None),
        "has_document": document is not None,
        "extension": suffix,
        "mime": document.mime_type if document is not None else None,
        "size": document.file_size if document is not None else None,
    }


def _log_document_event(
    stage: str,
    *,
    state: str | None,
    **extra: object,
) -> None:
    logger.info(
        "scenario=document action=%s fsm_state=%s content_type=%s has_document=%s "
        "extension=%s mime=%s size=%s",
        stage,
        state,
        extra.get("content_type"),
        extra.get("has_document"),
        extra.get("extension"),
        extra.get("mime"),
        extra.get("size"),
    )


async def download_telegram_document(bot: Bot, file_id: str, destination: Path) -> None:
    """Download a Telegram file via get_file + download_file, then wait until it is on disk."""
    telegram_file = await bot.get_file(file_id)
    file_path = getattr(telegram_file, "file_path", None)
    if not file_path:
        raise DocumentProcessingError("download_failed")
    await bot.download_file(file_path, destination=destination)
    if not destination.is_file() or destination.stat().st_size == 0:
        raise DocumentProcessingError("download_failed")


ERROR_KEYS = {
    **SUMMARY_ERROR_KEYS,
    "unsupported_format": "error_unsupported_document",
    "file_too_large": "error_document_too_large",
    "too_many_pages": "error_too_many_pages",
    "pdf_encrypted": "error_pdf_encrypted",
    "file_corrupt": "error_file_corrupt",
    "docx_unreadable": "error_docx_unreadable",
    "txt_encoding": "error_txt_encoding",
    "no_text": "error_document_no_text",
    "pdf_scanned": "error_pdf_scanned",
    "document_language": "error_document_language",
    "document_too_long": "error_document_too_long",
    "too_many_chunks": "error_too_many_chunks",
    "download_failed": "error_document_download",
    "content_mismatch": "error_content_mismatch",
    "legacy_word_doc": "error_legacy_word_doc",
}


def _error_text(code: str, interface_language: str, **format_kwargs: object) -> str:
    key = ERROR_KEYS.get(code, "error_unexpected")
    text = get_text(key, interface_language)
    if format_kwargs:
        return text.format(**format_kwargs)
    return text


def _document_limits() -> DocumentLimits:
    settings = get_settings()
    return DocumentLimits(
        max_size_bytes=settings.max_document_size_mb * 1024 * 1024,
        max_pages=settings.max_document_pages,
        max_chars=settings.max_document_chars,
        min_text_chars=settings.min_document_text_chars,
        chunk_chars=settings.document_chunk_chars,
        max_chunks=settings.max_document_chunks,
    )


@router.message(SummaryStates.waiting_for_document, HasTelegramDocument())
async def on_waiting_document(message: Message, state: FSMContext, bot: Bot) -> None:
    """Accept a PDF, DOCX, or TXT file and build key points from it."""
    current_state = await state.get_state()
    meta = _document_meta(message)
    _log_document_event("received", state=current_state, **meta)
    if message.from_user is None or message.document is None:
        logger.warning(
            "scenario=document action=skip fsm_state=%s reason=missing_user_or_document",
            current_state,
        )
        return

    interface_language = await _interface_language(message.from_user.id)
    settings = get_settings()
    limits = _document_limits()
    document = message.document
    started = time.perf_counter()

    if is_legacy_word_doc(document.file_name, document.mime_type):
        logger.warning(
            "scenario=document action=error error_type=unsupported_format "
            "extension=.doc mime=%s size=%s",
            meta["mime"],
            document.file_size,
        )
        await message.answer(_error_text("legacy_word_doc", interface_language))
        await state.set_state(SummaryStates.waiting_for_document)
        return

    if exceeds_document_size(document.file_size, settings.max_document_size_mb):
        logger.warning(
            "scenario=document action=file_too_large size=%s extension=%s mime=%s",
            document.file_size,
            meta["extension"],
            meta["mime"],
        )
        await message.answer(
            _error_text(
                "file_too_large",
                interface_language,
                max_mb=settings.max_document_size_mb,
            )
        )
        return

    await message.answer(get_text("processing_document", interface_language))
    try:
        with document_workdir() as directory:
            staging = directory / "upload.bin"
            logger.info(
                "scenario=document action=download fsm_state=%s extension=%s mime=%s size=%s",
                current_state,
                meta["extension"],
                meta["mime"],
                meta["size"],
            )
            try:
                await download_telegram_document(bot, document.file_id, staging)
            except DocumentProcessingError:
                raise
            except Exception:
                logger.exception("scenario=document action=download_failed")
                raise DocumentProcessingError("download_failed")

            content = staging.read_bytes()
            kind = validate_document(
                filename=document.file_name,
                mime_type=document.mime_type,
                file_size=document.file_size or len(content),
                content=content,
                limits=limits,
            )
            path = unique_document_path(directory, KIND_TO_EXTENSION[kind])
            path.write_bytes(content)
            logger.info(
                "scenario=document action=extract kind=%s extension=%s size=%s",
                kind,
                meta["extension"],
                len(content),
            )
            extracted = extract_text(path, kind, limits)
            logger.debug("scenario=document action=temp_cleanup")
    except DocumentProcessingError as err:
        extra: dict[str, object] = {}
        if err.code == "file_too_large":
            extra["max_mb"] = settings.max_document_size_mb
        elif err.code == "too_many_pages":
            extra["max_pages"] = settings.max_document_pages
        elif err.code in {"document_too_long", "too_many_chunks"}:
            extra["max_chars"] = settings.max_document_chars
        logger.warning(
            "scenario=document action=error error_type=%s size=%s extension=%s mime=%s duration_ms=%s",
            err.code,
            document.file_size,
            meta["extension"],
            meta["mime"],
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text(err.code, interface_language, **extra))
        return
    except Exception:
        logger.exception(
            "scenario=document action=unexpected size=%s extension=%s mime=%s duration_ms=%s",
            document.file_size,
            meta["extension"],
            meta["mime"],
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text("unexpected", interface_language))
        return

    language = detect_document_language(extracted.text)
    if language is None:
        logger.warning(
            "scenario=document action=language_unsupported chars=%s kind=%s",
            extracted.chars,
            extracted.kind,
        )
        await message.answer(_error_text("document_language", interface_language))
        return

    if not settings.has_openai_api_key:
        await message.answer(_summary_error_text("service_unavailable", interface_language))
        return

    await message.answer(get_text("processing_summary", interface_language))
    logger.info(
        "scenario=document action=summary_begin language=%s kind=%s pages=%s chars=%s model=%s",
        language,
        extracted.kind,
        extracted.pages,
        extracted.chars,
        settings.openai_text_model,
    )
    try:
        points = await create_document_summary(
            extracted.text,
            language,
            settings.summary_min_points,
            settings.summary_max_points,
            chunk_chars=settings.document_chunk_chars,
            max_chunks=settings.max_document_chunks,
            max_document_chars=settings.max_document_chars,
            min_chars=settings.min_summary_chars,
            max_chars=settings.max_summary_chars,
            model=settings.openai_text_model,
        )
    except SummaryServiceError as err:
        extra = {}
        if err.code == "text_too_long":
            extra["max_chars"] = settings.max_summary_chars
        elif err.code in {"document_too_long", "too_many_chunks"}:
            extra["max_chars"] = settings.max_document_chars
        logger.warning(
            "scenario=document action=summary_error error_type=%s language=%s chars=%s duration_ms=%s",
            err.code,
            language,
            extracted.chars,
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text(err.code, interface_language, **extra))
        return
    except Exception:
        logger.exception(
            "scenario=document action=summary_unexpected language=%s chars=%s duration_ms=%s",
            language,
            extracted.chars,
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text("unexpected", interface_language))
        return

    await save_last_summary(state, points, language, source_type="document")
    logger.info(
        "scenario=document action=done language=%s kind=%s pages=%s chars=%s points=%s duration_ms=%s",
        language,
        extracted.kind,
        extracted.pages,
        extracted.chars,
        len(points),
        int((time.perf_counter() - started) * 1000),
    )
    await _send_summary_result(
        message,
        interface_language,
        points,
        result_markup=document_summary_result_keyboard(interface_language),
    )


@router.message(SummaryStates.waiting_for_document, F.text, ~HasTelegramDocument())
async def on_waiting_document_text(message: Message, state: FSMContext) -> None:
    """Reject typed messages while a document is expected."""
    if message.from_user is None:
        return
    logger.warning("scenario=document action=invalid_content")
    _log_document_event(
        "waiting_got_text",
        state=await state.get_state(),
        **_document_meta(message),
    )
    interface_language = await _interface_language(message.from_user.id)
    await message.answer(get_text("waiting_invalid_document", interface_language))


@router.message(SummaryStates.waiting_for_document)
async def on_waiting_invalid_document(message: Message, state: FSMContext) -> None:
    """Keep waiting if the user sent a non-document message."""
    if message.from_user is None:
        return
    logger.warning("scenario=document action=invalid_content")
    _log_document_event(
        "waiting_invalid",
        state=await state.get_state(),
        **_document_meta(message),
    )
    interface_language = await _interface_language(message.from_user.id)
    await message.answer(get_text("waiting_invalid_document", interface_language))
