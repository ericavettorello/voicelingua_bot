"""Tests for audio format checks, size limits, FFmpeg, and temp cleanup."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app.locales.translator import SUPPORTED_LANGUAGES, is_supported_language
from app.services.audio_service import (
    ALLOWED_EXTENSIONS,
    AudioProcessingError,
    audio_workdir,
    convert_ogg_to_mp3,
    exceeds_size_limit,
    is_allowed_extension,
    is_supported_upload,
    max_audio_size_bytes,
)


def test_supported_audio_languages() -> None:
    assert SUPPORTED_LANGUAGES == frozenset({"ru", "en", "it"})
    assert is_supported_language("ru")
    assert is_supported_language("en")
    assert is_supported_language("it")
    assert not is_supported_language("fr")


def test_allowed_extensions() -> None:
    for extension in (
        ".mp3",
        ".mp4",
        ".mpeg",
        ".mpga",
        ".m4a",
        ".wav",
        ".webm",
        ".ogg",
        ".oga",
    ):
        assert is_allowed_extension(extension)
    assert ALLOWED_EXTENSIONS == {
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


def test_reject_unsupported_files() -> None:
    assert is_supported_upload("notes.txt", "text/plain") is False
    assert is_supported_upload("archive.zip", "application/zip") is False
    assert is_supported_upload("photo.jpg", "image/jpeg") is False
    assert is_supported_upload("movie.mp4", "video/mp4") is False
    assert is_supported_upload("track.mp3", "audio/mpeg") is True
    assert is_supported_upload("voice.ogg", "audio/ogg") is True
    assert is_supported_upload("clip.webm", "video/webm") is False


def test_size_limit_uses_configured_megabytes() -> None:
    assert max_audio_size_bytes(20) == 20 * 1024 * 1024
    assert exceeds_size_limit(20 * 1024 * 1024, 20) is False
    assert exceeds_size_limit(20 * 1024 * 1024 + 1, 20) is True
    assert exceeds_size_limit(None, 20) is False


def test_audio_workdir_cleanup() -> None:
    with audio_workdir() as directory:
        sample = directory / "sample.mp3"
        sample.write_bytes(b"abc")
        assert sample.exists()
        saved = directory
    assert saved.exists() is False


def test_missing_ffmpeg_is_handled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "input.ogg"
    source.write_bytes(b"ogg-bytes")
    output = tmp_path / "output.mp3"

    async def fake_exec(*_args: object, **_kwargs: object) -> object:
        raise FileNotFoundError("ffmpeg")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    with pytest.raises(AudioProcessingError) as error:
        asyncio.run(convert_ogg_to_mp3(source, output, timeout_seconds=1))
    assert error.value.code == "ffmpeg_missing"
