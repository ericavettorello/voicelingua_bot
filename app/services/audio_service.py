"""Audio format checks and FFmpeg conversion for Telegram voice notes."""

from __future__ import annotations

import asyncio
import logging
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

logger = logging.getLogger(__name__)

FFMPEG_EXECUTABLE = "ffmpeg"
CONVERSION_EXTENSIONS = frozenset({".ogg", ".oga"})
ALLOWED_EXTENSIONS = frozenset(
    {
        ".mp3",
        ".mp4",
        ".mpeg",
        ".mpga",
        ".m4a",
        ".wav",
        ".webm",
        ".ogg",
        ".oga",
    }
)
ALLOWED_AUDIO_MIMES = frozenset(
    {
        "audio/mpeg",
        "audio/mp3",
        "audio/mp4",
        "audio/m4a",
        "audio/x-m4a",
        "audio/mpga",
        "audio/wav",
        "audio/x-wav",
        "audio/wave",
        "audio/webm",
        "audio/ogg",
        "audio/opus",
        "audio/vorbis",
        "audio/oga",
        "application/ogg",
        "application/octet-stream",
    }
)
MIME_TO_EXTENSION = {
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/mp4": ".mp4",
    "audio/m4a": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/mpga": ".mpga",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/wave": ".wav",
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/opus": ".ogg",
    "audio/vorbis": ".ogg",
    "audio/oga": ".oga",
    "application/ogg": ".ogg",
}


class AudioProcessingError(Exception):
    """Raised when audio cannot be prepared for transcription."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def max_audio_size_bytes(max_size_mb: int) -> int:
    """Convert the configured megabyte limit to bytes."""
    return max_size_mb * 1024 * 1024


def exceeds_size_limit(file_size: int | None, max_size_mb: int) -> bool:
    """Return True if Telegram file_size is present and above the limit."""
    if file_size is None:
        return False
    return file_size > max_audio_size_bytes(max_size_mb)


def normalize_extension(filename: str | None) -> str:
    """Return a lowercase extension, or an empty string if it is missing."""
    if not filename:
        return ""
    suffix = Path(filename).suffix.lower()
    if suffix == ".oga":
        return ".oga"
    return suffix


def is_allowed_extension(extension: str) -> bool:
    """Return True if the extension is accepted for transcription."""
    return extension.lower() in ALLOWED_EXTENSIONS


def is_allowed_mime_type(mime_type: str | None) -> bool:
    """Return True if the MIME type is missing or belongs to allowed audio types."""
    if not mime_type:
        return True
    mime = mime_type.split(";", 1)[0].strip().lower()
    if mime.startswith(("image/", "video/", "text/")):
        return False
    if mime.startswith("application/") and mime not in {
        "application/ogg",
        "application/octet-stream",
    }:
        return False
    if mime.startswith("audio/"):
        return True
    return mime in ALLOWED_AUDIO_MIMES


def is_supported_upload(filename: str | None, mime_type: str | None) -> bool:
    """Return True if a document/audio upload looks like supported audio."""
    extension = normalize_extension(filename)
    if extension:
        if not is_allowed_extension(extension):
            return False
        return is_allowed_mime_type(mime_type)

    if not mime_type:
        return False
    mime = mime_type.split(";", 1)[0].strip().lower()
    return mime in MIME_TO_EXTENSION


def extension_for_upload(filename: str | None, mime_type: str | None) -> str:
    """Return a safe allowed extension for a validated upload."""
    extension = normalize_extension(filename)
    if is_allowed_extension(extension):
        return extension
    if mime_type:
        mime = mime_type.split(";", 1)[0].strip().lower()
        mapped = MIME_TO_EXTENSION.get(mime)
        if mapped:
            return mapped
    return ""


def needs_conversion(extension: str) -> bool:
    """Return True if the file must be converted from OGG/Opus to MP3."""
    return extension.lower() in CONVERSION_EXTENSIONS


def unique_audio_path(directory: Path, extension: str) -> Path:
    """Build a unique path inside directory using only a trusted extension."""
    safe_extension = extension.lower()
    if not is_allowed_extension(safe_extension):
        raise AudioProcessingError("unsupported_format")
    return directory / f"{uuid4().hex}{safe_extension}"


@contextmanager
def audio_workdir() -> Iterator[Path]:
    """Create a unique temporary directory and delete it afterwards."""
    with tempfile.TemporaryDirectory(
        prefix="voicelingua_",
        ignore_cleanup_errors=True,
    ) as directory:
        yield Path(directory)
    logger.debug("temp_workdir_removed kind=audio")


def _subprocess_kwargs() -> dict[str, int]:
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


async def convert_ogg_to_mp3(
    input_path: Path,
    output_path: Path,
    timeout_seconds: float,
) -> Path:
    """Convert OGG/Opus audio to MP3 with FFmpeg. Never use shell=True."""
    if not input_path.is_file() or input_path.stat().st_size == 0:
        raise AudioProcessingError("empty_or_corrupt")

    command = [
        FFMPEG_EXECUTABLE,
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-b:a",
        "64k",
        str(output_path),
    ]

    started = time.perf_counter()
    logger.info("scenario=transcription action=ffmpeg_begin")
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            **_subprocess_kwargs(),
        )
    except FileNotFoundError as exc:
        logger.error("scenario=transcription action=ffmpeg_missing")
        raise AudioProcessingError("ffmpeg_missing") from exc
    except OSError as exc:
        logger.error(
            "scenario=transcription action=ffmpeg_error error_type=%s",
            type(exc).__name__,
        )
        raise AudioProcessingError("conversion_error") from exc

    try:
        _stdout, _stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=timeout_seconds,
        )
    except TimeoutError as exc:
        process.kill()
        await process.communicate()
        logger.warning(
            "scenario=transcription action=ffmpeg_timeout duration_ms=%s",
            int((time.perf_counter() - started) * 1000),
        )
        raise AudioProcessingError("timeout") from exc

    duration_ms = int((time.perf_counter() - started) * 1000)
    if process.returncode != 0:
        logger.error(
            "scenario=transcription action=ffmpeg_failed returncode=%s duration_ms=%s",
            process.returncode,
            duration_ms,
        )
        raise AudioProcessingError("conversion_error")

    if not output_path.is_file() or output_path.stat().st_size == 0:
        logger.warning(
            "scenario=transcription action=ffmpeg_empty returncode=%s duration_ms=%s",
            process.returncode,
            duration_ms,
        )
        raise AudioProcessingError("empty_or_corrupt")

    logger.info(
        "scenario=transcription action=ffmpeg_done returncode=%s duration_ms=%s",
        process.returncode,
        duration_ms,
    )
    return output_path
