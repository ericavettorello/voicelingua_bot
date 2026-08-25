"""Handlers for audio transcription."""

from __future__ import annotations

import logging
import time

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards.main_menu import main_menu_keyboard
from app.bot.keyboards.transcription import (
    AudioLanguageCallback,
    TranscriptionActionCallback,
    audio_language_keyboard,
    transcription_cancel_keyboard,
    transcription_result_keyboard,
)
from app.bot.states.memory import clear_scenario, save_last_transcription
from app.bot.states.transcription import TranscriptionStates
from app.config import get_settings
from app.database.repository import get_user_language
from app.locales.translator import all_translations, get_text, is_supported_language
from app.services.audio_service import (
    AudioProcessingError,
    audio_workdir,
    convert_ogg_to_mp3,
    exceeds_size_limit,
    extension_for_upload,
    is_supported_upload,
    needs_conversion,
    unique_audio_path,
)
from app.services.transcription_service import TranscriptionServiceError, transcribe_audio
from app.utils.message_splitter import split_message

router = Router(name="transcription")
logger = logging.getLogger(__name__)

ERROR_KEYS = {
    "unsupported_format": "error_unsupported_format",
    "file_too_large": "error_file_too_large",
    "empty_or_corrupt": "error_empty_or_corrupt",
    "ffmpeg_missing": "error_ffmpeg_missing",
    "conversion_error": "error_conversion",
    "openai_unavailable": "error_openai_unavailable",
    "invalid_api_key": "error_invalid_api_key",
    "timeout": "error_timeout",
    "empty_transcription": "error_empty_transcription",
    "unexpected": "error_unexpected",
    "service_unavailable": "error_service_unavailable",
}


async def _interface_language(user_id: int) -> str:
    language = await get_user_language(user_id)
    return language or "en"


def _error_text(code: str, interface_language: str, **format_kwargs: object) -> str:
    key = ERROR_KEYS.get(code, "error_unexpected")
    text = get_text(key, interface_language)
    if format_kwargs:
        return text.format(**format_kwargs)
    return text


async def _show_audio_language_prompt(
    message: Message,
    interface_language: str,
) -> None:
    await message.answer(
        get_text("choose_audio_language", interface_language),
        reply_markup=audio_language_keyboard(interface_language),
    )


async def start_transcription_flow(message: Message, state: FSMContext) -> None:
    """Ask the user to choose the audio language."""
    if message.from_user is None:
        return
    await clear_scenario(state)
    interface_language = await _interface_language(message.from_user.id)
    logger.info("scenario=transcription action=start")
    await _show_audio_language_prompt(message, interface_language)


@router.callback_query(AudioLanguageCallback.filter())
async def on_audio_language_selected(
    callback: CallbackQuery,
    callback_data: AudioLanguageCallback,
    state: FSMContext,
) -> None:
    """Store the audio language and wait for an audio file."""
    audio_language = callback_data.code
    if not is_supported_language(audio_language):
        await callback.answer()
        return

    interface_language = await _interface_language(callback.from_user.id)
    await state.set_state(TranscriptionStates.waiting_for_audio)
    await state.update_data(audio_language=audio_language)
    logger.debug("scenario=transcription action=wait_audio language=%s", audio_language)
    await callback.answer()

    prompt = get_text(f"send_audio_{audio_language}", interface_language)
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            prompt,
            reply_markup=transcription_cancel_keyboard(interface_language),
        )


@router.callback_query(TranscriptionActionCallback.filter(F.action == "cancel"))
async def on_transcription_cancel(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Leave the transcription flow and restore the main menu."""
    await clear_scenario(state)
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            get_text("welcome", interface_language),
            reply_markup=main_menu_keyboard(interface_language),
        )


@router.callback_query(TranscriptionActionCallback.filter(F.action == "new_audio"))
async def on_new_audio(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    """Restart audio language selection after a completed transcription."""
    await clear_scenario(state)
    interface_language = await _interface_language(callback.from_user.id)
    await callback.answer()
    if isinstance(callback.message, Message):
        await _show_audio_language_prompt(callback.message, interface_language)


@router.message(TranscriptionStates.waiting_for_audio, F.voice)
async def on_waiting_voice(message: Message, state: FSMContext) -> None:
    """Accept a Telegram voice message."""
    if message.voice is None:
        return
    await _transcribe_telegram_file(
        message,
        state,
        file_id=message.voice.file_id,
        file_size=message.voice.file_size,
        filename="voice.ogg",
        mime_type=message.voice.mime_type or "audio/ogg",
    )


@router.message(TranscriptionStates.waiting_for_audio, F.audio)
async def on_waiting_audio(message: Message, state: FSMContext) -> None:
    """Accept a Telegram audio object."""
    if message.audio is None:
        return
    await _transcribe_telegram_file(
        message,
        state,
        file_id=message.audio.file_id,
        file_size=message.audio.file_size,
        filename=message.audio.file_name,
        mime_type=message.audio.mime_type,
    )


@router.message(TranscriptionStates.waiting_for_audio, F.document)
async def on_waiting_document(message: Message, state: FSMContext) -> None:
    """Accept an audio file sent as a document."""
    if message.document is None:
        return
    await _transcribe_telegram_file(
        message,
        state,
        file_id=message.document.file_id,
        file_size=message.document.file_size,
        filename=message.document.file_name,
        mime_type=message.document.mime_type,
    )


@router.message(TranscriptionStates.waiting_for_audio)
async def on_waiting_invalid(message: Message, state: FSMContext) -> None:
    """Keep waiting if the user sent text or an unsupported file."""
    if message.from_user is None:
        return
    logger.warning("scenario=transcription action=invalid_content")
    interface_language = await _interface_language(message.from_user.id)
    await message.answer(get_text("waiting_invalid_content", interface_language))


@router.message(F.text.in_(all_translations("btn_transcribe")))
async def on_transcribe_button(message: Message, state: FSMContext) -> None:
    """Start transcription from the main menu button."""
    await start_transcription_flow(message, state)


async def _transcribe_telegram_file(
    message: Message,
    state: FSMContext,
    *,
    file_id: str,
    file_size: int | None,
    filename: str | None,
    mime_type: str | None,
) -> None:
    if message.from_user is None:
        return

    user_id = message.from_user.id
    interface_language = await _interface_language(user_id)
    data = await state.get_data()
    audio_language = data.get("audio_language")
    if not isinstance(audio_language, str) or not is_supported_language(audio_language):
        await start_transcription_flow(message, state)
        return

    settings = get_settings()
    extension = extension_for_upload(filename, mime_type)
    if exceeds_size_limit(file_size, settings.max_audio_size_mb):
        logger.warning(
            "scenario=transcription action=file_too_large size=%s extension=%s mime=%s",
            file_size,
            extension or "unknown",
            mime_type,
        )
        await message.answer(
            _error_text(
                "file_too_large",
                interface_language,
                max_mb=settings.max_audio_size_mb,
            )
        )
        return

    if not is_supported_upload(filename, mime_type):
        logger.warning(
            "scenario=transcription action=unsupported_format size=%s mime=%s",
            file_size,
            mime_type,
        )
        await message.answer(_error_text("unsupported_format", interface_language))
        return

    if not extension:
        logger.warning("scenario=transcription action=unsupported_format mime=%s", mime_type)
        await message.answer(_error_text("unsupported_format", interface_language))
        return

    if file_size == 0:
        logger.warning("scenario=transcription action=empty_or_corrupt extension=%s", extension)
        await message.answer(_error_text("empty_or_corrupt", interface_language))
        return

    await message.answer(get_text("processing_audio", interface_language))
    started = time.perf_counter()
    logger.info(
        "scenario=transcription action=download size=%s extension=%s mime=%s language=%s",
        file_size,
        extension,
        mime_type,
        audio_language,
    )

    try:
        with audio_workdir() as directory:
            source_path = unique_audio_path(directory, extension)
            await message.bot.download(file_id, destination=source_path)
            if not source_path.is_file() or source_path.stat().st_size == 0:
                raise AudioProcessingError("empty_or_corrupt")
            downloaded_size = source_path.stat().st_size
            if exceeds_size_limit(downloaded_size, settings.max_audio_size_mb):
                raise AudioProcessingError("file_too_large")

            if needs_conversion(extension):
                logger.info(
                    "scenario=transcription action=ffmpeg_convert size=%s language=%s",
                    downloaded_size,
                    audio_language,
                )
                prepared_path = unique_audio_path(directory, ".mp3")
                await convert_ogg_to_mp3(
                    source_path,
                    prepared_path,
                    timeout_seconds=settings.openai_timeout_seconds,
                )
            else:
                prepared_path = source_path

            if not settings.has_openai_api_key:
                raise TranscriptionServiceError("service_unavailable")

            logger.info(
                "scenario=transcription action=openai_begin size=%s language=%s model=%s",
                prepared_path.stat().st_size,
                audio_language,
                settings.openai_transcription_model,
            )
            transcription = await transcribe_audio(
                prepared_path,
                audio_language,
                model=settings.openai_transcription_model,
            )
            logger.debug("scenario=transcription action=temp_cleanup")
    except AudioProcessingError as exc:
        logger.warning(
            "scenario=transcription action=audio_error error_type=%s language=%s size=%s duration_ms=%s",
            exc.code,
            audio_language,
            file_size,
            int((time.perf_counter() - started) * 1000),
        )
        extra = {}
        if exc.code == "file_too_large":
            extra["max_mb"] = settings.max_audio_size_mb
        await message.answer(_error_text(exc.code, interface_language, **extra))
        return
    except TranscriptionServiceError as exc:
        logger.error(
            "scenario=transcription action=openai_error error_type=%s language=%s size=%s duration_ms=%s",
            exc.code,
            audio_language,
            file_size,
            int((time.perf_counter() - started) * 1000),
        )
        extra = {}
        if exc.code == "file_too_large":
            extra["max_mb"] = settings.max_audio_size_mb
        await message.answer(_error_text(exc.code, interface_language, **extra))
        return
    except Exception:
        logger.exception(
            "scenario=transcription action=unexpected language=%s size=%s duration_ms=%s",
            audio_language,
            file_size,
            int((time.perf_counter() - started) * 1000),
        )
        await message.answer(_error_text("unexpected", interface_language))
        return

    logger.info(
        "scenario=transcription action=done language=%s size=%s duration_ms=%s",
        audio_language,
        file_size,
        int((time.perf_counter() - started) * 1000),
    )
    await save_last_transcription(state, transcription, audio_language)
    header = get_text("transcription_header", interface_language)
    payload = f"{header}\n\n{transcription}"
    chunks = split_message(payload)
    result_markup = transcription_result_keyboard(interface_language)
    for index, chunk in enumerate(chunks):
        markup = result_markup if index == len(chunks) - 1 else None
        await message.answer(chunk, reply_markup=markup)
