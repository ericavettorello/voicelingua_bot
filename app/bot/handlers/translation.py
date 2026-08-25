"""Handlers for text translation."""

from __future__ import annotations

import logging
import time

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards.main_menu import main_menu_keyboard
from app.bot.handlers.document_translation import (
    ask_for_translation_document,
    run_stored_document_translation,
)
from app.bot.keyboards.transcription import TranscriptionActionCallback
from app.bot.keyboards.translation import (
    TranslateDirectionCallback,
    TranslationActionCallback,
    transcription_target_keyboard,
    translation_cancel_keyboard,
    translation_direction_keyboard,
    translation_result_keyboard,
    translation_source_keyboard,
)
from app.bot.states.memory import (
    MODE_DOCUMENT,
    MODE_DOCUMENT_RETRANSLATE,
    MODE_TRANSCRIPTION,
    MODE_TYPED,
    SOURCE_LANGUAGE_KEY,
    TARGET_LANGUAGE_KEY,
    TRANSLATION_MODE_KEY,
    clear_scenario,
    get_last_transcription,
    save_last_translation,
)
from app.bot.states.translation import TranslationStates
from app.config import get_settings
from app.database.repository import get_user_language
from app.locales.translator import all_translations, get_text, is_supported_language
from app.services.translation_service import (
    TranslationServiceError,
    is_valid_direction,
    translate_text,
)
from app.utils.message_splitter import split_message

router = Router(name="translation")
logger = logging.getLogger(__name__)

ERROR_KEYS = {
    "empty_text": "error_empty_text",
    "text_too_long": "error_text_too_long",
    "invalid_direction": "error_invalid_direction",
    "service_unavailable": "error_service_unavailable",
    "invalid_api_key": "error_invalid_api_key",
    "model_unavailable": "error_model_unavailable",
    "rate_limit": "error_rate_limit",
    "timeout": "error_timeout_translation",
    "openai_unavailable": "error_translation_unavailable",
    "empty_translation": "error_empty_translation",
    "unexpected": "error_unexpected",
}

_MENU_TEXTS = (
    all_translations("btn_transcribe")
    | all_translations("btn_translate")
    | all_translations("btn_key_points")
    | all_translations("btn_change_language")
    | all_translations("btn_help")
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


async def _return_to_menu(message: Message, state: FSMContext, interface_language: str) -> None:
    await clear_scenario(state)
    await message.answer(
        get_text("welcome", interface_language),
        reply_markup=main_menu_keyboard(interface_language),
    )


async def start_translation_flow(message: Message, state: FSMContext) -> None:
    """Ask the user to choose a translation direction."""
    if message.from_user is None:
        return
    await clear_scenario(state)
    interface_language = await _interface_language(message.from_user.id)
    logger.info("scenario=translation action=start")
    await message.answer(
        get_text("choose_translation_direction", interface_language),
        reply_markup=translation_direction_keyboard(interface_language),
    )


async def _ask_for_text(
    message: Message,
    state: FSMContext,
    source_language: str,
    target_language: str,
    interface_language: str,
) -> None:
    await state.set_state(TranslationStates.waiting_for_text)
    await state.update_data(
        source_language=source_language,
        target_language=target_language,
        translation_mode=MODE_TYPED,
    )
    await message.answer(
        get_text("send_text_for_translation", interface_language),
        reply_markup=translation_cancel_keyboard(interface_language),
    )


async def _send_translation_result(
    message: Message,
    interface_language: str,
    translation: str,
) -> None:
    header = get_text("translation_header", interface_language)
    payload = f"{header}\n\n{translation}"
    chunks = split_message(payload)
    result_markup = translation_result_keyboard(interface_language)
    for index, chunk in enumerate(chunks):
        markup = result_markup if index == len(chunks) - 1 else None
        await message.answer(chunk, reply_markup=markup)
    await message.answer(
        get_text("welcome", interface_language).split("\n", 1)[0],
        reply_markup=main_menu_keyboard(interface_language),
    )


async def _perform_translation(
    message: Message,
    state: FSMContext,
    *,
    text: str,
    source_language: str,
    target_language: str,
    interface_language: str,
    user_id: int,
) -> None:
    settings = get_settings()
    if not settings.has_openai_api_key:
        await message.answer(_error_text("service_unavailable", interface_language))
        return

    await message.answer(get_text("processing_translation", interface_language))
    started = time.perf_counter()
    logger.info(
        "scenario=translation action=begin source=%s target=%s chars=%s",
        source_language,
        target_language,
        len(text.strip()),
    )
    try:
        translation = await translate_text(
            text,
            source_language,
            target_language,
            model=settings.openai_text_model,
            max_chars=settings.max_translation_chars,
        )
    except TranslationServiceError as exc:
        extra: dict[str, object] = {}
        if exc.code == "text_too_long":
            extra["max_chars"] = settings.max_translation_chars
        logger.warning(
            "scenario=translation action=error error_type=%s source=%s target=%s chars=%s duration_ms=%s",
            exc.code,
            source_language,
            target_language,
            len(text.strip()),
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text(exc.code, interface_language, **extra))
        return
    except Exception:
        logger.exception(
            "scenario=translation action=unexpected source=%s target=%s chars=%s duration_ms=%s",
            source_language,
            target_language,
            len(text.strip()),
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text("unexpected", interface_language))
        return

    logger.info(
        "scenario=translation action=done source=%s target=%s chars=%s duration_ms=%s",
        source_language,
        target_language,
        len(text.strip()),
        int((time.perf_counter() - started) * 1000),
    )

    await save_last_translation(state, translation, target_language)
    await _send_translation_result(message, interface_language, translation)


@router.callback_query(TranscriptionActionCallback.filter(F.action == "translate"))
async def on_translate_transcription(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Show two target languages for the latest transcription."""
    interface_language = await _interface_language(callback.from_user.id)
    text, source_language = await get_last_transcription(state)
    await callback.answer()
    if text is None or source_language is None:
        if isinstance(callback.message, Message):
            await callback.message.answer(
                get_text("transcription_unavailable", interface_language)
            )
        return

    await state.update_data(translation_mode=MODE_TRANSCRIPTION)
    if isinstance(callback.message, Message):
        await callback.message.answer(
            get_text("choose_translation_direction", interface_language),
            reply_markup=transcription_target_keyboard(
                source_language,
                interface_language,
            ),
        )


@router.callback_query(TranslateDirectionCallback.filter())
async def on_direction_selected(
    callback: CallbackQuery,
    callback_data: TranslateDirectionCallback,
    state: FSMContext,
) -> None:
    """Store the chosen pair or immediately translate a transcription."""
    source_language = callback_data.source
    target_language = callback_data.target
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()

    if not is_supported_language(source_language) or not is_supported_language(
        target_language
    ) or not is_valid_direction(source_language, target_language):
        if isinstance(callback.message, Message):
            await callback.message.answer(
                _error_text("invalid_direction", interface_language)
            )
        return

    data = await state.get_data()
    mode = data.get(TRANSLATION_MODE_KEY)
    current_state = await state.get_state()
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)

    if mode == MODE_DOCUMENT_RETRANSLATE:
        if isinstance(callback.message, Message):
            await run_stored_document_translation(
                callback.message,
                state,
                source_language=source_language,
                target_language=target_language,
                interface_language=interface_language,
            )
        return

    if mode == MODE_DOCUMENT and current_state in {
        TranslationStates.waiting_for_document.state,
        TranslationStates.confirming_language.state,
        TranslationStates.waiting_for_source.state,
    }:
        if isinstance(callback.message, Message):
            await ask_for_translation_document(
                callback.message,
                state,
                source_language,
                target_language,
                interface_language,
            )
        return

    if mode == MODE_TRANSCRIPTION:
        text, stored_source = await get_last_transcription(state)
        if text is None or stored_source is None:
            if isinstance(callback.message, Message):
                await callback.message.answer(
                    get_text("transcription_unavailable", interface_language)
                )
            return
        if stored_source != source_language:
            if isinstance(callback.message, Message):
                await callback.message.answer(
                    _error_text("invalid_direction", interface_language)
                )
            return
        if isinstance(callback.message, Message):
            await _perform_translation(
                callback.message,
                state,
                text=text,
                source_language=source_language,
                target_language=target_language,
                interface_language=interface_language,
                user_id=callback.from_user.id,
            )
        return

    await state.set_state(TranslationStates.waiting_for_source)
    await state.update_data(
        source_language=source_language,
        target_language=target_language,
        translation_mode=MODE_TYPED,
    )
    if isinstance(callback.message, Message):
        await callback.message.answer(
            get_text("choose_translation_source", interface_language),
            reply_markup=translation_source_keyboard(interface_language),
        )


@router.callback_query(
    TranslationActionCallback.filter(F.action == "type_text"),
    TranslationStates.waiting_for_source,
)
async def on_translation_type_text(callback: CallbackQuery, state: FSMContext) -> None:
    """Keep the existing typed-text translation scenario."""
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
        if isinstance(callback.message, Message):
            await callback.message.answer(_error_text("invalid_direction", interface_language))
        return
    await state.set_state(TranslationStates.waiting_for_text)
    await state.update_data(
        source_language=source_language,
        target_language=target_language,
        translation_mode=MODE_TYPED,
    )
    if isinstance(callback.message, Message):
        await callback.message.answer(
            get_text("send_text_for_translation", interface_language),
            reply_markup=translation_cancel_keyboard(interface_language),
        )


@router.callback_query(
    TranslationActionCallback.filter(F.action == "send_document"),
    TranslationStates.waiting_for_source,
)
async def on_translation_send_document(callback: CallbackQuery, state: FSMContext) -> None:
    """Switch to the document translation wait state."""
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
        if isinstance(callback.message, Message):
            await callback.message.answer(_error_text("invalid_direction", interface_language))
        return
    await state.set_state(TranslationStates.waiting_for_document)
    await state.update_data(
        source_language=source_language,
        target_language=target_language,
        translation_mode=MODE_DOCUMENT,
    )
    if isinstance(callback.message, Message):
        await callback.message.answer(
            get_text("send_document_for_translation", interface_language),
            reply_markup=translation_cancel_keyboard(interface_language),
        )


@router.callback_query(TranslationActionCallback.filter(F.action == "cancel"))
@router.callback_query(TranslationActionCallback.filter(F.action == "main_menu"))
async def on_translation_leave(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Cancel translation and return to the main menu."""
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await _return_to_menu(callback.message, state, interface_language)


@router.callback_query(TranslationActionCallback.filter(F.action == "another"))
async def on_translate_another(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Open direction selection for another typed translation."""
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    data = await state.get_data()
    preserved = {
        key: data[key]
        for key in ("last_transcription", "transcription_language")
        if key in data
    }
    await state.set_state(None)
    await state.set_data(preserved)
    await state.update_data(translation_mode=MODE_TYPED)
    if isinstance(callback.message, Message):
        await callback.message.answer(
            get_text("choose_translation_direction", interface_language),
            reply_markup=translation_direction_keyboard(interface_language),
        )


@router.message(TranslationStates.waiting_for_text, F.text)
async def on_waiting_text(message: Message, state: FSMContext) -> None:
    """Translate a typed message after direction selection."""
    if message.from_user is None:
        return
    interface_language = await _interface_language(message.from_user.id)
    raw_text = message.text or ""
    if raw_text.startswith("/") or raw_text in _MENU_TEXTS:
        await message.answer(get_text("waiting_invalid_translation", interface_language))
        return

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

    settings = get_settings()
    try:
        from app.services.translation_service import prepare_translation_text

        cleaned = prepare_translation_text(raw_text, settings.max_translation_chars)
    except TranslationServiceError as exc:
        extra = {}
        if exc.code == "text_too_long":
            extra["max_chars"] = settings.max_translation_chars
        await message.answer(_error_text(exc.code, interface_language, **extra))
        return

    await _perform_translation(
        message,
        state,
        text=cleaned,
        source_language=source_language,
        target_language=target_language,
        interface_language=interface_language,
        user_id=message.from_user.id,
    )


@router.message(TranslationStates.waiting_for_text)
async def on_waiting_invalid_translation(message: Message) -> None:
    """Keep waiting if the user sent a non-text message."""
    if message.from_user is None:
        return
    logger.warning("scenario=translation action=invalid_content")
    interface_language = await _interface_language(message.from_user.id)
    await message.answer(get_text("waiting_invalid_translation", interface_language))


@router.message(F.text.in_(all_translations("btn_translate")))
async def on_translate_button(message: Message, state: FSMContext) -> None:
    """Start translation from the main menu button."""
    await start_translation_flow(message, state)
