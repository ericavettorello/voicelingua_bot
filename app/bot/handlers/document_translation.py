"""Handlers for translating uploaded PDF, DOCX, and TXT documents."""

from __future__ import annotations

import logging
import time
from contextlib import suppress
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from app.bot.handlers.document_summary import HasTelegramDocument, download_telegram_document
from app.bot.keyboards.main_menu import main_menu_keyboard
from app.bot.keyboards.translation import (
    TARGET_LABELS,
    TranslationActionCallback,
    confirm_document_language_keyboard,
    document_translation_result_keyboard,
    transcription_target_keyboard,
    translation_cancel_keyboard,
    translation_direction_keyboard,
)
from app.bot.states.memory import (
    LAST_DOCUMENT_BLOCKS_KEY,
    LAST_DOCUMENT_KIND_KEY,
    LAST_DOCUMENT_LANGUAGE_KEY,
    LAST_DOCUMENT_SOURCE_BYTES_KEY,
    MODE_DOCUMENT,
    MODE_DOCUMENT_RETRANSLATE,
    SOURCE_LANGUAGE_KEY,
    TARGET_LANGUAGE_KEY,
    TRANSLATION_MODE_KEY,
    get_last_document_source_bytes,
    get_last_document_structure,
    save_last_document_structure,
)
from app.bot.states.translation import TranslationStates
from app.config import get_settings
from app.database.repository import get_user_language
from app.locales.translator import get_text, is_supported_language
from app.services.document_service import (
    KIND_TO_EXTENSION,
    DocumentLimits,
    DocumentProcessingError,
    document_workdir,
    exceeds_document_size,
    is_legacy_word_doc,
    unique_document_path,
    validate_document,
)
from app.services.document_translation_service import (
    DocumentBlock,
    DocumentStructure,
    DocumentTranslationError,
    DocumentTranslationLimits,
    blocks_from_dicts,
    blocks_to_dicts,
    build_translated_file,
    detect_structure_language,
    extract_document_structure,
    translate_document_structure,
    translation_workdir,
)
from app.services.docx_translation_service import (
    DocxTranslationLimits,
    detect_docx_language,
    inspect_docx,
    translate_docx_document,
)
from app.services.translation_service import is_valid_direction

router = Router(name="document_translation")
logger = logging.getLogger(__name__)

ERROR_KEYS = {
    "unsupported_format": "error_unsupported_document",
    "file_too_large": "error_document_too_large",
    "too_many_pages": "error_too_many_pages",
    "pdf_encrypted": "error_pdf_encrypted",
    "file_corrupt": "error_file_corrupt",
    "docx_unreadable": "error_docx_unreadable",
    "txt_encoding": "error_txt_encoding",
    "no_text": "error_document_translation_empty",
    "pdf_scanned": "error_pdf_scanned",
    "document_too_long": "error_document_translation_too_long",
    "too_many_chunks": "error_too_many_chunks",
    "download_failed": "error_document_download",
    "content_mismatch": "error_content_mismatch",
    "language_mismatch": "error_document_language_mismatch",
    "incomplete": "error_document_translation_incomplete",
    "api_status_incomplete": "error_document_translation_incomplete",
    "max_output_tokens": "error_document_translation_incomplete",
    "refusal": "error_document_translation_incomplete",
    "parsed_output_missing": "error_document_translation_incomplete",
    "missing_unit_ids": "error_document_translation_incomplete",
    "duplicate_unit_ids": "error_document_translation_incomplete",
    "unexpected_unit_ids": "error_document_translation_incomplete",
    "empty_translation": "error_document_translation_incomplete",
    "parse_error": "error_document_translation_incomplete",
    "legacy_word_doc": "error_legacy_word_doc",
    "build_failed": "error_document_translation_build",
    "structure_failed": "error_document_translation_structure",
    "unreadable_result": "error_document_translation_unreadable",
    "send_failed": "error_document_translation_send",
    "timeout": "error_document_translation_timeout",
    "service_unavailable": "error_service_unavailable",
    "invalid_api_key": "error_invalid_api_key",
    "model_unavailable": "error_model_unavailable",
    "rate_limit": "error_rate_limit",
    "openai_unavailable": "error_translation_unavailable",
    "invalid_direction": "error_invalid_direction",
    "unexpected": "error_unexpected",
}

_REPAIRABLE_CODES = frozenset(
    {
        "unsupported_format",
        "file_too_large",
        "too_many_pages",
        "pdf_encrypted",
        "file_corrupt",
        "docx_unreadable",
        "txt_encoding",
        "no_text",
        "pdf_scanned",
        "document_too_long",
        "too_many_chunks",
        "download_failed",
        "content_mismatch",
        "language_mismatch",
        "incomplete",
        "api_status_incomplete",
        "max_output_tokens",
        "refusal",
        "parsed_output_missing",
        "missing_unit_ids",
        "duplicate_unit_ids",
        "unexpected_unit_ids",
        "empty_translation",
        "parse_error",
        "legacy_word_doc",
        "build_failed",
        "structure_failed",
        "unreadable_result",
        "send_failed",
        "timeout",
        "openai_unavailable",
        "service_unavailable",
        "rate_limit",
        "model_unavailable",
        "invalid_api_key",
    }
)


async def _interface_language(user_id: int) -> str:
    language = await get_user_language(user_id)
    return language or "en"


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
        max_chars=settings.max_document_translation_chars,
        min_text_chars=settings.min_document_text_chars,
        chunk_chars=settings.document_translation_chunk_chars,
        max_chunks=settings.max_document_translation_chunks,
    )


def _docx_translation_limits() -> DocxTranslationLimits:
    settings = get_settings()
    return DocxTranslationLimits(
        max_chars=settings.max_document_translation_chars,
        max_chunks=settings.max_document_translation_chunks,
        timeout_seconds=settings.document_translation_timeout_seconds,
        min_text_chars=settings.min_document_text_chars,
        batch_max_units=settings.docx_translation_batch_max_units,
        batch_max_chars=settings.docx_translation_batch_max_chars,
        max_output_tokens=settings.docx_translation_max_output_tokens,
        max_retries=settings.docx_translation_max_retries,
        single_retry=settings.docx_translation_single_retry,
        reasoning_effort=settings.docx_translation_reasoning_effort,
    )


def _translation_limits() -> DocumentTranslationLimits:
    settings = get_settings()
    return DocumentTranslationLimits(
        max_chars=settings.max_document_translation_chars,
        chunk_chars=settings.document_translation_chunk_chars,
        max_chunks=settings.max_document_translation_chunks,
        timeout_seconds=settings.document_translation_timeout_seconds,
        min_text_chars=settings.min_document_text_chars,
    )


def _document_meta(message: Message) -> dict[str, object]:
    document = message.document
    filename = document.file_name if document is not None else None
    suffix = Path(filename).suffix.lower() if filename else ""
    return {
        "extension": suffix,
        "mime": document.mime_type if document is not None else None,
        "size": document.file_size if document is not None else None,
    }


def _language_label(code: str) -> str:
    return TARGET_LABELS.get(code, code.upper())


async def ask_for_translation_document(
    message: Message,
    state: FSMContext,
    source_language: str,
    target_language: str,
    interface_language: str,
) -> None:
    """Enter the wait-for-document state after a source choice."""
    await state.set_state(TranslationStates.waiting_for_document)
    await state.update_data(
        source_language=source_language,
        target_language=target_language,
        translation_mode=MODE_DOCUMENT,
    )
    await message.answer(
        get_text("send_document_for_translation", interface_language),
        reply_markup=translation_cancel_keyboard(interface_language),
    )


async def run_stored_document_translation(
    message: Message,
    state: FSMContext,
    *,
    source_language: str,
    target_language: str,
    interface_language: str,
) -> None:
    """Translate a previously extracted document into another language."""
    stored, kind, language = await get_last_document_structure(state)
    if stored is None or kind is None or language is None:
        await message.answer(_error_text("unexpected", interface_language))
        await state.set_state(TranslationStates.waiting_for_document)
        return
    if language != source_language:
        await message.answer(
            _error_text(
                "language_mismatch",
                interface_language,
                language=_language_label(source_language),
            ),
            reply_markup=translation_direction_keyboard(interface_language),
        )
        await state.set_state(TranslationStates.waiting_for_document)
        return
    source_bytes = await get_last_document_source_bytes(state)
    if kind == "docx":
        if not source_bytes:
            await message.answer(_error_text("unexpected", interface_language))
            await state.set_state(TranslationStates.waiting_for_document)
            return
        dummy = DocumentStructure(kind="docx", blocks=blocks_from_dicts(stored), pages=None, chars=0)
        dummy.chars = sum(
            len(str(item.get("text") or "")) for item in stored if item.get("translatable")
        )
        await _translate_and_send(
            message,
            state,
            structure=dummy,
            source_language=source_language,
            target_language=target_language,
            interface_language=interface_language,
            extension=".docx",
            size=len(source_bytes),
            source_bytes=bytes(source_bytes),
        )
        return
    structure = DocumentStructure(
        kind=kind,
        blocks=blocks_from_dicts(stored),
        pages=None,
        chars=sum(
            len(str(item.get("text") or "")) for item in stored if item.get("translatable")
        ),
    )
    await _translate_and_send(
        message,
        state,
        structure=structure,
        source_language=source_language,
        target_language=target_language,
        interface_language=interface_language,
        extension=KIND_TO_EXTENSION.get(kind, ""),
        size=None,
    )


async def _keep_waiting_for_document(state: FSMContext) -> None:
    await state.set_state(TranslationStates.waiting_for_document)


async def _translate_and_send(
    message: Message,
    state: FSMContext,
    *,
    structure: DocumentStructure,
    source_language: str,
    target_language: str,
    interface_language: str,
    extension: str,
    size: int | None,
    source_bytes: bytes | None = None,
) -> None:
    settings = get_settings()
    if not settings.has_openai_api_key:
        await message.answer(_error_text("service_unavailable", interface_language))
        await _keep_waiting_for_document(state)
        return

    await state.set_state(TranslationStates.processing_document)
    status = await message.answer(get_text("document_translation_started", interface_language))
    started = time.perf_counter()
    logger.info(
        "scenario=document_translation action=translate_begin source=%s target=%s "
        "kind=%s extension=%s size=%s chars=%s blocks=%s",
        source_language,
        target_language,
        structure.kind,
        extension,
        size,
        structure.chars,
        len(structure.blocks),
    )

    async def progress(event: str, current: int, total: int) -> None:
        if event == "read":
            text = get_text("document_translation_read", interface_language)
        elif event == "preserving":
            text = get_text("document_translation_preserving", interface_language)
        elif event == "chunk":
            text = get_text("document_translation_progress", interface_language).format(
                current=current,
                total=total,
            )
        elif event == "building":
            text = get_text("document_translation_building", interface_language)
        elif event == "validating":
            text = get_text("document_translation_validating", interface_language)
        else:
            return
        with suppress(TelegramBadRequest):
            await status.edit_text(text)

    await progress("read", 0, 0)
    fallbacks = 0
    try:
        with translation_workdir() as directory:
            if structure.kind == "docx":
                if not source_bytes:
                    raise DocumentTranslationError("build_failed")
                source_path = directory / "source.docx"
                source_path.write_bytes(source_bytes)
                result, fallbacks = await translate_docx_document(
                    source_path,
                    directory,
                    source_language,
                    target_language,
                    model=settings.openai_text_model,
                    limits=_docx_translation_limits(),
                    progress=progress,
                )
            else:
                translations = await translate_document_structure(
                    structure,
                    source_language,
                    target_language,
                    model=settings.openai_text_model,
                    limits=_translation_limits(),
                    progress=progress,
                )
                await progress("building", 0, 0)
                result = build_translated_file(
                    structure,
                    translations,
                    directory,
                    source_language,
                    target_language,
                )
            caption = get_text("document_translation_done", interface_language)
            if fallbacks:
                caption = (
                    f"{caption}\n"
                    f"{get_text('document_translation_partial_formatting', interface_language)}"
                )
            try:
                await message.answer_document(
                    FSInputFile(result.path, filename=result.filename),
                    caption=caption,
                    reply_markup=document_translation_result_keyboard(interface_language),
                )
            except Exception as exc:
                logger.warning(
                    "scenario=document_translation action=send_failed error_type=%s "
                    "source=%s target=%s kind=%s duration_ms=%s",
                    type(exc).__name__,
                    source_language,
                    target_language,
                    structure.kind,
                    int((time.perf_counter() - started) * 1000),
                )
                raise DocumentTranslationError("send_failed") from exc
    except (DocumentTranslationError, DocumentProcessingError) as exc:
        extra: dict[str, object] = {}
        if exc.code == "document_too_long":
            extra["max_chars"] = settings.max_document_translation_chars
        logger.warning(
            "scenario=document_translation action=error error_type=%s source=%s "
            "target=%s kind=%s extension=%s size=%s chars=%s duration_ms=%s",
            exc.code,
            source_language,
            target_language,
            structure.kind,
            extension,
            size,
            structure.chars,
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text(exc.code, interface_language, **extra))
        if exc.code in _REPAIRABLE_CODES:
            await _keep_waiting_for_document(state)
        return
    except Exception:
        logger.exception(
            "scenario=document_translation action=unexpected source=%s target=%s "
            "kind=%s extension=%s size=%s duration_ms=%s",
            source_language,
            target_language,
            structure.kind,
            extension,
            size,
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text("unexpected", interface_language))
        await _keep_waiting_for_document(state)
        return

    with suppress(TelegramBadRequest):
        await status.edit_text(get_text("document_translation_done", interface_language))

    await save_last_document_structure(
        state,
        blocks_to_dicts(structure.blocks),
        kind=structure.kind,
        language=source_language,
        source_language=source_language,
        target_language=target_language,
        source_bytes=source_bytes,
    )
    await message.answer(
        get_text("welcome", interface_language).split("\n", 1)[0],
        reply_markup=main_menu_keyboard(interface_language),
    )
    logger.info(
        "scenario=document_translation action=sent source=%s target=%s kind=%s "
        "extension=%s size=%s chars=%s blocks=%s duration_ms=%s",
        source_language,
        target_language,
        structure.kind,
        extension,
        size,
        structure.chars,
        len(structure.blocks),
        int((time.perf_counter() - started) * 1000),
    )


@router.message(TranslationStates.waiting_for_document, HasTelegramDocument())
async def on_waiting_translation_document(
    message: Message,
    state: FSMContext,
    bot: Bot,
) -> None:
    """Accept a PDF, DOCX, or TXT file and translate it."""
    current_state = await state.get_state()
    meta = _document_meta(message)
    logger.info(
        "scenario=document_translation action=received fsm_state=%s extension=%s mime=%s size=%s",
        current_state,
        meta["extension"],
        meta["mime"],
        meta["size"],
    )
    if message.from_user is None or message.document is None:
        return

    interface_language = await _interface_language(message.from_user.id)
    settings = get_settings()
    data = await state.get_data()
    source_language = data.get(SOURCE_LANGUAGE_KEY)
    target_language = data.get(TARGET_LANGUAGE_KEY)
    if (
        not isinstance(source_language, str)
        or not isinstance(target_language, str)
        or not is_valid_direction(source_language, target_language)
    ):
        await message.answer(_error_text("invalid_direction", interface_language))
        return

    document = message.document
    started = time.perf_counter()
    if is_legacy_word_doc(document.file_name, document.mime_type):
        logger.warning(
            "scenario=document_translation action=error error_type=unsupported_format "
            "extension=.doc mime=%s size=%s",
            meta["mime"],
            document.file_size,
        )
        await message.answer(_error_text("legacy_word_doc", interface_language))
        await _keep_waiting_for_document(state)
        return
    if exceeds_document_size(document.file_size, settings.max_document_size_mb):
        logger.warning(
            "scenario=document_translation action=file_too_large size=%s extension=%s mime=%s",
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

    source_bytes: bytes | None = None
    detected_language: str | None = None
    structure: DocumentStructure | None = None
    try:
        with document_workdir() as directory:
            staging = directory / "upload.bin"
            try:
                await download_telegram_document(bot, document.file_id, staging)
            except DocumentProcessingError:
                raise
            except Exception:
                logger.exception("scenario=document_translation action=download_failed")
                raise DocumentProcessingError("download_failed")

            content = staging.read_bytes()
            kind = validate_document(
                filename=document.file_name,
                mime_type=document.mime_type,
                file_size=document.file_size or len(content),
                content=content,
                limits=_document_limits(),
            )
            path = unique_document_path(directory, KIND_TO_EXTENSION[kind])
            path.write_bytes(content)
            logger.info(
                "scenario=document_translation action=extract kind=%s extension=%s size=%s",
                kind,
                meta["extension"],
                len(content),
            )
            if kind == "docx":
                source_bytes = content
                inspection = inspect_docx(path)
                limits = _translation_limits()
                if inspection.translatable_chars < limits.min_text_chars:
                    raise DocumentProcessingError("no_text")
                if inspection.translatable_chars > limits.max_chars:
                    raise DocumentTranslationError("document_too_long")
                structure = DocumentStructure(
                    kind="docx",
                    blocks=[
                        DocumentBlock(
                            id="docx_0001",
                            kind="paragraph",
                            text="body",
                            translatable=True,
                        )
                    ],
                    pages=None,
                    chars=inspection.translatable_chars,
                )
                detected_language = detect_docx_language(inspection)
            else:
                structure = extract_document_structure(
                    path,
                    kind,
                    _document_limits(),
                    _translation_limits(),
                )
                detected_language = detect_structure_language(structure)
            logger.info(
                "scenario=document_translation action=upload_bytes_ready kind=%s "
                "bytes_kept=%s staging_removed=true",
                kind,
                source_bytes is not None,
            )
    except DocumentProcessingError as err:
        extra: dict[str, object] = {}
        if err.code == "file_too_large":
            extra["max_mb"] = settings.max_document_size_mb
        elif err.code == "too_many_pages":
            extra["max_pages"] = settings.max_document_pages
        logger.warning(
            "scenario=document_translation action=error error_type=%s size=%s "
            "extension=%s mime=%s duration_ms=%s",
            err.code,
            document.file_size,
            meta["extension"],
            meta["mime"],
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text(err.code, interface_language, **extra))
        return
    except DocumentTranslationError as err:
        extra = {}
        if err.code == "document_too_long":
            extra["max_chars"] = settings.max_document_translation_chars
        logger.warning(
            "scenario=document_translation action=error error_type=%s size=%s "
            "extension=%s mime=%s duration_ms=%s",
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
            "scenario=document_translation action=unexpected size=%s extension=%s mime=%s duration_ms=%s",
            document.file_size,
            meta["extension"],
            meta["mime"],
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text("unexpected", interface_language))
        return

    if structure is None:
        await message.answer(_error_text("unexpected", interface_language))
        return

    detected = detected_language
    if detected is None:
        await state.set_state(TranslationStates.confirming_language)
        payload = {
            LAST_DOCUMENT_BLOCKS_KEY: blocks_to_dicts(structure.blocks),
            LAST_DOCUMENT_KIND_KEY: structure.kind,
            LAST_DOCUMENT_LANGUAGE_KEY: source_language,
            SOURCE_LANGUAGE_KEY: source_language,
            TARGET_LANGUAGE_KEY: target_language,
            TRANSLATION_MODE_KEY: MODE_DOCUMENT,
        }
        if source_bytes:
            payload[LAST_DOCUMENT_SOURCE_BYTES_KEY] = source_bytes
        await state.update_data(**payload)
        await message.answer(
            get_text("confirm_document_language", interface_language).format(
                language=_language_label(source_language),
            ),
            reply_markup=confirm_document_language_keyboard(
                source_language,
                interface_language,
            ),
        )
        return

    if detected != source_language:
        logger.warning(
            "scenario=document_translation action=language_mismatch detected=%s source=%s kind=%s chars=%s",
            detected,
            source_language,
            structure.kind,
            structure.chars,
        )
        await message.answer(
            _error_text(
                "language_mismatch",
                interface_language,
                language=_language_label(source_language),
            ),
            reply_markup=translation_direction_keyboard(interface_language),
        )
        await _keep_waiting_for_document(state)
        return

    await _translate_and_send(
        message,
        state,
        structure=structure,
        source_language=source_language,
        target_language=target_language,
        interface_language=interface_language,
        extension=str(meta["extension"]),
        size=document.file_size,
        source_bytes=source_bytes,
    )


@router.message(TranslationStates.waiting_for_document, F.text, ~HasTelegramDocument())
async def on_waiting_translation_document_text(message: Message) -> None:
    """Reject typed messages while a translation document is expected."""
    if message.from_user is None:
        return
    logger.warning("scenario=document_translation action=invalid_content")
    interface_language = await _interface_language(message.from_user.id)
    await message.answer(get_text("waiting_invalid_document_translation", interface_language))


@router.message(TranslationStates.waiting_for_document)
async def on_waiting_invalid_translation_document(message: Message) -> None:
    """Keep waiting if the user sent a non-document message."""
    if message.from_user is None:
        return
    logger.warning("scenario=document_translation action=invalid_content")
    interface_language = await _interface_language(message.from_user.id)
    await message.answer(get_text("waiting_invalid_document_translation", interface_language))


@router.callback_query(
    TranslationActionCallback.filter(F.action == "confirm_language"),
    TranslationStates.confirming_language,
)
async def on_confirm_document_language(callback: CallbackQuery, state: FSMContext) -> None:
    """Continue translation after the user confirms a weakly detected language."""
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    data = await state.get_data()
    source_language = data.get(SOURCE_LANGUAGE_KEY)
    target_language = data.get(TARGET_LANGUAGE_KEY)
    if not isinstance(callback.message, Message):
        return
    if (
        not isinstance(source_language, str)
        or not isinstance(target_language, str)
        or not is_valid_direction(source_language, target_language)
    ):
        await callback.message.answer(_error_text("invalid_direction", interface_language))
        return
    await run_stored_document_translation(
        callback.message,
        state,
        source_language=source_language,
        target_language=target_language,
        interface_language=interface_language,
    )


@router.callback_query(TranslationActionCallback.filter(F.action == "change_direction"))
async def on_change_document_direction(callback: CallbackQuery, state: FSMContext) -> None:
    """Let the user pick a different translation direction after a language warning."""
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    await state.set_state(TranslationStates.waiting_for_document)
    await state.update_data(translation_mode=MODE_DOCUMENT)
    if isinstance(callback.message, Message):
        with suppress(TelegramBadRequest):
            await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            get_text("choose_translation_direction", interface_language),
            reply_markup=translation_direction_keyboard(interface_language),
        )


@router.callback_query(TranslationActionCallback.filter(F.action == "translate_other"))
async def on_translate_document_other_language(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Offer the remaining target languages for the stored document."""
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    _stored, _kind, language = await get_last_document_structure(state)
    if language is None or not is_supported_language(language):
        if isinstance(callback.message, Message):
            await callback.message.answer(_error_text("unexpected", interface_language))
        return
    await state.update_data(
        translation_mode=MODE_DOCUMENT_RETRANSLATE,
        source_language=language,
    )
    if isinstance(callback.message, Message):
        await callback.message.answer(
            get_text("choose_translation_direction", interface_language),
            reply_markup=transcription_target_keyboard(language, interface_language),
        )


@router.callback_query(TranslationActionCallback.filter(F.action == "another_document"))
async def on_translate_another_document(callback: CallbackQuery, state: FSMContext) -> None:
    """Keep the current direction and wait for another document."""
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    data = await state.get_data()
    source_language = data.get(SOURCE_LANGUAGE_KEY)
    target_language = data.get(TARGET_LANGUAGE_KEY)
    if not isinstance(callback.message, Message):
        return
    if (
        not isinstance(source_language, str)
        or not isinstance(target_language, str)
        or not is_valid_direction(source_language, target_language)
    ):
        await callback.message.answer(
            get_text("choose_translation_direction", interface_language),
            reply_markup=translation_direction_keyboard(interface_language),
        )
        return
    await ask_for_translation_document(
        callback.message,
        state,
        source_language,
        target_language,
        interface_language,
    )
