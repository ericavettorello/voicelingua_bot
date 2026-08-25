"""Tests for OpenAI transcription with mocks only."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.transcription_service import (
    TranscriptionServiceError,
    build_transcription_request_kwargs,
    transcribe_audio,
)


class _FakeTranscriptions:
    def __init__(self, result: object | None = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[dict[str, object]] = []

    async def create(
        self,
        model: str,
        file: object,
        languages: list[str] | None = None,
        extra_body: dict[str, object] | None = None,
    ) -> object:
        self.calls.append(
            {
                "model": model,
                "file": file,
                "languages": languages,
                "extra_body": extra_body,
            }
        )
        if self.error is not None:
            raise self.error
        return self.result


class _FakeAudio:
    def __init__(self, transcriptions: _FakeTranscriptions) -> None:
        self.transcriptions = transcriptions


class _FakeClient:
    def __init__(self, transcriptions: _FakeTranscriptions) -> None:
        self.audio = _FakeAudio(transcriptions)


class AuthenticationError(Exception):
    """Name-compatible stand-in for openai.AuthenticationError."""


def test_request_kwargs_prefer_languages_parameter() -> None:
    async def create(model: str, file: object, languages: list[str] | None = None) -> None:
        return None

    kwargs = build_transcription_request_kwargs(create, "gpt-transcribe", object(), "it")
    assert kwargs["languages"] == ["it"]
    assert "language" not in kwargs
    assert "extra_body" not in kwargs


def test_request_kwargs_use_extra_body_when_languages_missing() -> None:
    async def create(model: str, file: object, extra_body: dict[str, object] | None = None) -> None:
        return None

    kwargs = build_transcription_request_kwargs(create, "gpt-transcribe", object(), "en")
    assert kwargs["extra_body"] == {"languages": ["en"]}
    assert "language" not in kwargs


def test_successful_transcription_with_mock(tmp_path: Path) -> None:
    audio_path = tmp_path / "sample.mp3"
    audio_path.write_bytes(b"ID3fake")
    transcriptions = _FakeTranscriptions(result=SimpleNamespace(text="  Hello world  "))
    client = _FakeClient(transcriptions)

    text = asyncio.run(
        transcribe_audio(
            audio_path,
            "en",
            client=client,
            model="gpt-transcribe",
        )
    )

    assert text == "Hello world"
    assert transcriptions.calls[0]["languages"] == ["en"]
    assert "language" not in transcriptions.calls[0]


def test_empty_openai_response(tmp_path: Path) -> None:
    audio_path = tmp_path / "sample.mp3"
    audio_path.write_bytes(b"ID3fake")
    client = _FakeClient(_FakeTranscriptions(result=SimpleNamespace(text="   ")))

    with pytest.raises(TranscriptionServiceError) as error:
        asyncio.run(
            transcribe_audio(
                audio_path,
                "ru",
                client=client,
                model="gpt-transcribe",
            )
        )
    assert error.value.code == "empty_transcription"


def test_openai_api_error(tmp_path: Path) -> None:
    audio_path = tmp_path / "sample.mp3"
    audio_path.write_bytes(b"ID3fake")
    client = _FakeClient(_FakeTranscriptions(error=AuthenticationError("denied")))

    with pytest.raises(TranscriptionServiceError) as error:
        asyncio.run(
            transcribe_audio(
                audio_path,
                "it",
                client=client,
                model="gpt-transcribe",
            )
        )
    assert error.value.code == "invalid_api_key"
