"""Handlers for key-point extraction."""

from __future__ import annotations

import logging
import time
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import BaseFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from app.bot.keyboards.main_menu import main_menu_keyboard
from app.bot.keyboards.summary import (
    SummaryActionCallback,
    SummaryLanguageCallback,
    SummaryTranslateCallback,
    SummaryWordCallback,
    document_summary_result_keyboard,
    summary_cancel_keyboard,
    summary_language_keyboard,
    summary_result_keyboard,
    summary_source_keyboard,
    summary_target_keyboard,
    summary_word_keyboard,
    summary_word_retry_keyboard,
)
from app.bot.keyboards.transcription import TranscriptionActionCallback
from app.bot.keyboards.translation import TranslationActionCallback
from app.bot.states.memory import (
    SUMMARY_SOURCE_LANGUAGE_KEY,
    clear_scenario,
    get_last_summary,
    get_stored_summary,
    get_last_transcription,
    get_last_translation,
    save_last_summary,
)
from app.bot.states.summary import SummaryStates
from app.config import get_settings
from app.database.repository import get_user_language
from app.locales.translator import all_translations, get_text, is_supported_language
from app.services.summary_service import (
    SummaryServiceError,
    create_summary,
    format_numbered_points,
    prepare_summary_text,
    translate_summary_points,
)
from app.services.translation_service import is_valid_direction
from app.services.word_export_service import (
    create_summary_docx,
    summary_docx_filename,
)
from app.utils.message_splitter import split_message

router = Router(name="summary")
logger = logging.getLogger(__name__)

ERROR_KEYS = {
    "text_too_short": "error_text_too_short",
    "text_too_long": "error_text_too_long",
    "unsupported_language": "error_unsupported_summary_language",
    "service_unavailable": "error_service_unavailable",
    "invalid_api_key": "error_invalid_api_key",
    "model_unavailable": "error_model_unavailable",
    "rate_limit": "error_rate_limit",
    "timeout": "error_timeout_summary",
    "openai_unavailable": "error_summary_unavailable",
    "invalid_summary": "error_invalid_summary",
    "empty_points": "error_invalid_summary",
    "too_few_points": "error_too_few_points",
    "too_many_points": "error_too_many_points",
    "empty_translation": "error_empty_translation",
    "invalid_direction": "error_invalid_direction",
    "unexpected": "error_unexpected",
}

_MENU_TEXTS = (
    all_translations("btn_transcribe")
    | all_translations("btn_translate")
    | all_translations("btn_key_points")
    | all_translations("btn_change_language")
    | all_translations("btn_help")
)


class _WithoutTelegramDocument(BaseFilter):
    """Keep typed-text handlers from matching a file upload."""

    async def __call__(self, message: Message) -> bool:
        return message.document is None


async def _interface_language(user_id: int) -> str:
    language = await get_user_language(user_id)
    return language or "en"


def _error_text(code: str, interface_language: str, **format_kwargs: object) -> str:
    key = ERROR_KEYS.get(code, "error_unexpected")
    text = get_text(key, interface_language)
    if format_kwargs:
        return text.format(**format_kwargs)
    return text


async def _return_to_menu(message: Message, state: FSMContext, interface_language: str) -> None:
    await clear_scenario(state)
    await message.answer(
        get_text("welcome", interface_language),
        reply_markup=main_menu_keyboard(interface_language),
    )


async def start_summary_flow(message: Message, state: FSMContext) -> None:
    """Ask the user to choose a typed-text or document source."""
    if message.from_user is None:
        return
    await clear_scenario(state)
    interface_language = await _interface_language(message.from_user.id)
    logger.info("scenario=summary action=start")
    await message.answer(
        get_text("choose_summary_source", interface_language),
        reply_markup=summary_source_keyboard(interface_language),
    )


async def _send_summary_result(
    message: Message,
    interface_language: str,
    points: list[str],
    result_markup=None,
) -> None:
    header = get_text("summary_header", interface_language)
    payload = f"{header}\n\n{format_numbered_points(points)}"
    chunks = split_message(payload)
    markup = result_markup or summary_result_keyboard(interface_language)
    for index, chunk in enumerate(chunks):
        keyboard = markup if index == len(chunks) - 1 else None
        await message.answer(chunk, reply_markup=keyboard)
    await message.answer(
        get_text("summary_word_question", interface_language),
        reply_markup=summary_word_keyboard(interface_language),
    )


def _summary_actions(interface_language: str, source_type: str | None):
    if source_type == "document":
        return document_summary_result_keyboard(interface_language)
    return summary_result_keyboard(interface_language)


async def _perform_summary(
    message: Message,
    state: FSMContext,
    *,
    text: str,
    language: str,
    interface_language: str,
    user_id: int,
    source_type: str = "text",
) -> None:
    settings = get_settings()
    if not settings.has_openai_api_key:
        await message.answer(_error_text("service_unavailable", interface_language))
        return

    await message.answer(get_text("processing_summary", interface_language))
    started = time.perf_counter()
    logger.info(
        "scenario=summary action=begin language=%s chars=%s model=%s",
        language,
        len(text.strip()),
        settings.openai_text_model,
    )
    try:
        points = await create_summary(
            text,
            language,
            settings.summary_min_points,
            settings.summary_max_points,
            model=settings.openai_text_model,
            min_chars=settings.min_summary_chars,
            max_chars=settings.max_summary_chars,
        )
    except SummaryServiceError as exc:
        extra: dict[str, object] = {}
        if exc.code == "text_too_long":
            extra["max_chars"] = settings.max_summary_chars
        logger.warning(
            "scenario=summary action=error error_type=%s language=%s chars=%s duration_ms=%s",
            exc.code,
            language,
            len(text.strip()),
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text(exc.code, interface_language, **extra))
        return
    except Exception:
        logger.exception(
            "scenario=summary action=unexpected language=%s chars=%s duration_ms=%s",
            language,
            len(text.strip()),
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text("unexpected", interface_language))
        return

    await save_last_summary(state, points, language, source_type=source_type)
    logger.info(
        "scenario=summary action=done language=%s chars=%s points=%s duration_ms=%s",
        language,
        len(text.strip()),
        len(points),
        int((time.perf_counter() - started) * 1000),
    )
    await _send_summary_result(message, interface_language, points)


@router.callback_query(TranscriptionActionCallback.filter(F.action == "key_points"))
async def on_summary_from_transcription(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Build key points from the latest transcription."""
    interface_language = await _interface_language(callback.from_user.id)
    text, language = await get_last_transcription(state)
    await callback.answer()
    if text is None or language is None:
        if isinstance(callback.message, Message):
            await callback.message.answer(
                get_text("transcription_unavailable", interface_language)
            )
        return
    if isinstance(callback.message, Message):
        await _perform_summary(
            callback.message,
            state,
            text=text,
            language=language,
            interface_language=interface_language,
            user_id=callback.from_user.id,
            source_type="audio",
        )


@router.callback_query(TranslationActionCallback.filter(F.action == "key_points"))
async def on_summary_from_translation(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Build key points from the latest translation."""
    interface_language = await _interface_language(callback.from_user.id)
    text, language = await get_last_translation(state)
    await callback.answer()
    if text is None or language is None:
        if isinstance(callback.message, Message):
            await callback.message.answer(
                get_text("stored_translation_unavailable", interface_language)
            )
        return
    if isinstance(callback.message, Message):
        await _perform_summary(
            callback.message,
            state,
            text=text,
            language=language,
            interface_language=interface_language,
            user_id=callback.from_user.id,
            source_type="translation",
        )


@router.callback_query(SummaryLanguageCallback.filter(F.kind == "language"))
async def on_summary_language_selected(
    callback: CallbackQuery,
    callback_data: SummaryLanguageCallback,
    state: FSMContext,
) -> None:
    """Store the source language and wait for text."""
    language = callback_data.code
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    if not is_supported_language(language):
        if isinstance(callback.message, Message):
            await callback.message.answer(
                _error_text("unsupported_language", interface_language)
            )
        return

    await state.set_state(SummaryStates.waiting_for_text)
    await state.update_data(summary_source_language=language)
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            get_text("send_text_for_summary", interface_language),
            reply_markup=summary_cancel_keyboard(interface_language),
        )


@router.callback_query(SummaryActionCallback.filter(F.action == "type_text"))
async def on_summary_type_text(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Ask for the source-text language after the user chooses typed input."""
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    await state.set_state(None)
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            get_text("choose_summary_language", interface_language),
            reply_markup=summary_language_keyboard(interface_language),
        )


@router.callback_query(SummaryActionCallback.filter(F.action == "send_document"))
@router.callback_query(SummaryActionCallback.filter(F.action == "another_document"))
async def on_summary_send_document(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Wait for a PDF, DOCX, or TXT upload."""
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    await state.set_state(SummaryStates.waiting_for_document)
    logger.info(
        "scenario=document action=wait fsm_state=%s",
        await state.get_state(),
    )
    if isinstance(callback.message, Message):
        with suppress(TelegramBadRequest):
            await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            get_text("send_document_for_summary", interface_language),
            reply_markup=summary_cancel_keyboard(interface_language),
        )


@router.callback_query(SummaryActionCallback.filter(F.action == "cancel"))
@router.callback_query(SummaryActionCallback.filter(F.action == "main_menu"))
async def on_summary_leave(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Cancel the summary flow and return to the main menu."""
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await _return_to_menu(callback.message, state, interface_language)


@router.callback_query(SummaryActionCallback.filter(F.action == "another"))
async def on_summary_another(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Start source-language selection for another text."""
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    await state.set_state(None)
    if isinstance(callback.message, Message):
        await callback.message.answer(
            get_text("choose_summary_source", interface_language),
            reply_markup=summary_source_keyboard(interface_language),
        )


@router.callback_query(SummaryActionCallback.filter(F.action == "translate"))
async def on_translate_summary(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Show two target languages for the latest key points."""
    interface_language = await _interface_language(callback.from_user.id)
    points, language = await get_last_summary(state)
    await callback.answer()
    if points is None or language is None:
        if isinstance(callback.message, Message):
            await callback.message.answer(
                get_text("summary_unavailable", interface_language)
            )
        return
    if isinstance(callback.message, Message):
        await callback.message.answer(
            get_text("choose_translation_direction", interface_language),
            reply_markup=summary_target_keyboard(language, interface_language),
        )


@router.callback_query(SummaryWordCallback.filter(F.action == "no"))
async def on_summary_word_no(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Decline export without clearing current key points."""
    interface_language = await _interface_language(callback.from_user.id)
    stored = await get_stored_summary(state)
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    if stored is None:
        await callback.message.answer(
            get_text("summary_word_unavailable", interface_language),
            reply_markup=main_menu_keyboard(interface_language),
        )
        return
    with suppress(TelegramBadRequest):
        await callback.message.edit_reply_markup(
            reply_markup=_summary_actions(interface_language, stored.source_type)
        )


@router.callback_query(SummaryWordCallback.filter(F.action == "yes"))
async def on_summary_word_yes(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Create and send a local DOCX export of the current FSM key points."""
    interface_language = await _interface_language(callback.from_user.id)
    stored = await get_stored_summary(state)
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    if stored is None or stored.language not in {"ru", "en", "it"}:
        await callback.message.answer(
            get_text("summary_word_unavailable", interface_language),
            reply_markup=main_menu_keyboard(interface_language),
        )
        return

    started = time.perf_counter()
    logger.info(
        "scenario=summary_word_export action=begin language=%s points_count=%s",
        stored.language,
        len(stored.points),
    )
    with suppress(TelegramBadRequest):
        await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(get_text("summary_word_creating", interface_language))

    temporary: TemporaryDirectory[str] | None = None
    try:
        temporary = TemporaryDirectory(prefix="voicelingua_summary_")
        filename = summary_docx_filename(stored.language)
        output_path = Path(temporary.name) / filename
        try:
            create_summary_docx(
                stored.points,
                stored.language,
                stored.source_type,
                output_path,
                created_at=stored.created_at,
            )
        except Exception:
            logger.exception(
                "scenario=summary_word_export action=error "
                "error_type=docx_creation_failed language=%s points_count=%s",
                stored.language,
                len(stored.points),
            )
            await callback.message.answer(
                get_text("error_summary_word_creation", interface_language),
                reply_markup=summary_word_retry_keyboard(interface_language),
            )
            return

        size = output_path.stat().st_size
        try:
            await callback.message.answer_document(
                FSInputFile(output_path, filename=filename),
                caption=get_text("summary_word_ready", interface_language),
            )
        except Exception:
            logger.exception(
                "scenario=summary_word_export action=error "
                "error_type=telegram_send_failed language=%s points_count=%s",
                stored.language,
                len(stored.points),
            )
            await callback.message.answer(
                get_text("error_summary_word_send", interface_language),
                reply_markup=summary_word_retry_keyboard(interface_language),
            )
            return

        logger.info(
            "scenario=summary_word_export action=sent language=%s points_count=%s "
            "size=%s duration_ms=%s",
            stored.language,
            len(stored.points),
            size,
            int((time.perf_counter() - started) * 1000),
        )
        await callback.message.answer(
            get_text("summary_word_ready", interface_language),
            reply_markup=_summary_actions(interface_language, stored.source_type),
        )
    finally:
        if temporary is not None:
            temporary.cleanup()
        logger.info(
            "scenario=summary_word_export action=temp_cleanup success=true"
        )


@router.callback_query(SummaryTranslateCallback.filter())
async def on_summary_target_selected(
    callback: CallbackQuery,
    callback_data: SummaryTranslateCallback,
    state: FSMContext,
) -> None:
    """Translate stored key points into one other supported language."""
    source_language = callback_data.source
    target_language = callback_data.target
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    if not is_valid_direction(source_language, target_language):
        if isinstance(callback.message, Message):
            await callback.message.answer(
                _error_text("invalid_direction", interface_language)
            )
        return

    points, stored_language = await get_last_summary(state)
    if points is None or stored_language is None or stored_language != source_language:
        if isinstance(callback.message, Message):
            await callback.message.answer(
                get_text("summary_unavailable", interface_language)
            )
        return

    settings = get_settings()
    if not settings.has_openai_api_key:
        if isinstance(callback.message, Message):
            await callback.message.answer(
                _error_text("service_unavailable", interface_language)
            )
        return

    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(get_text("processing_translation", interface_language))

    logger.info(
        "scenario=summary action=translate_begin source=%s target=%s points=%s",
        source_language,
        target_language,
        len(points),
    )
    try:
        translated_points = await translate_summary_points(
            points,
            source_language,
            target_language,
            model=settings.openai_text_model,
            max_chars=settings.max_summary_chars,
        )
    except SummaryServiceError as exc:
        logger.warning(
            "scenario=summary action=translate_error error_type=%s source=%s target=%s",
            exc.code,
            source_language,
            target_language,
        )
        if isinstance(callback.message, Message):
            await callback.message.answer(_error_text(exc.code, interface_language))
        return
    except Exception:
        logger.exception(
            "scenario=summary action=translate_unexpected source=%s target=%s",
            source_language,
            target_language,
        )
        if isinstance(callback.message, Message):
            await callback.message.answer(_error_text("unexpected", interface_language))
        return

    await save_last_summary(
        state,
        translated_points,
        target_language,
        source_type="translation",
    )
    if isinstance(callback.message, Message):
        await _send_summary_result(callback.message, interface_language, translated_points)


@router.message(SummaryStates.waiting_for_text, F.text, _WithoutTelegramDocument())
async def on_waiting_summary_text(message: Message, state: FSMContext) -> None:
    """Extract key points from a typed message."""
    if message.from_user is None:
        return
    interface_language = await _interface_language(message.from_user.id)
    raw_text = message.text or ""
    if raw_text.startswith("/") or raw_text in _MENU_TEXTS:
        await message.answer(get_text("waiting_invalid_summary", interface_language))
        return

    data = await state.get_data()
    language = data.get(SUMMARY_SOURCE_LANGUAGE_KEY)
    if not isinstance(language, str) or not is_supported_language(language):
        await message.answer(_error_text("unsupported_language", interface_language))
        return

    settings = get_settings()
    try:
        cleaned = prepare_summary_text(
            raw_text,
            settings.min_summary_chars,
            settings.max_summary_chars,
        )
    except SummaryServiceError as exc:
        extra = {}
        if exc.code == "text_too_long":
            extra["max_chars"] = settings.max_summary_chars
        await message.answer(_error_text(exc.code, interface_language, **extra))
        return

    await _perform_summary(
        message,
        state,
        text=cleaned,
        language=language,
        interface_language=interface_language,
        user_id=message.from_user.id,
        source_type="text",
    )


@router.message(SummaryStates.waiting_for_text)
async def on_waiting_invalid_summary(
    message: Message,
    state: FSMContext,
    bot: Bot,
) -> None:
    """Keep waiting if the user sent a non-text message."""
    if message.from_user is None:
        return
    if message.document is not None:
        logger.info(
            "scenario=document action=reroute_from_text fsm_state=%s",
            await state.get_state(),
        )
        await state.set_state(SummaryStates.waiting_for_document)
        from app.bot.handlers.document_summary import on_waiting_document

        await on_waiting_document(message, state, bot)
        return
    interface_language = await _interface_language(message.from_user.id)
    logger.warning("scenario=summary action=invalid_content")
    await message.answer(get_text("waiting_invalid_summary", interface_language))


@router.message(F.text.in_(all_translations("btn_key_points")))
async def on_summary_button(message: Message, state: FSMContext) -> None:
    """Start key-point extraction from the main menu."""
    await start_summary_flow(message, state)
