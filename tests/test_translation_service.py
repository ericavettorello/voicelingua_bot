"""Tests for translation directions and mocked Responses API."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.config import DEFAULT_MAX_TRANSLATION_CHARS, DEFAULT_TEXT_MODEL
from app.services.translation_service import (
    ALLOWED_DIRECTIONS,
    TranslationServiceError,
    is_valid_direction,
    prepare_translation_text,
    target_languages_for,
    translate_text,
)


class _FakeResponses:
    def __init__(self, result: object | None = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[dict[str, object]] = []

    async def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


class _FakeClient:
    def __init__(self, responses: _FakeResponses) -> None:
        self.responses = responses


class AuthenticationError(Exception):
    """Name-compatible stand-in for openai.AuthenticationError."""


class APITimeoutError(Exception):
    """Name-compatible stand-in for openai.APITimeoutError."""


def test_allowed_translation_directions() -> None:
    assert ALLOWED_DIRECTIONS == frozenset(
        {
            ("ru", "en"),
            ("en", "ru"),
            ("ru", "it"),
            ("it", "ru"),
            ("en", "it"),
            ("it", "en"),
        }
    )
    for source, target in ALLOWED_DIRECTIONS:
        assert is_valid_direction(source, target) is True


def test_same_language_is_rejected() -> None:
    assert is_valid_direction("ru", "ru") is False
    assert is_valid_direction("en", "en") is False
    assert is_valid_direction("it", "it") is False
    assert is_valid_direction("fr", "en") is False


def test_translate_text_rejects_invalid_direction_without_api() -> None:
    responses = _FakeResponses(result=SimpleNamespace(output_text="ok"))
    client = _FakeClient(responses)
    with pytest.raises(TranslationServiceError) as error:
        asyncio.run(
            translate_text(
                "sample",
                "ru",
                "ru",
                client=client,
                model=DEFAULT_TEXT_MODEL,
                max_chars=12000,
            )
        )
    assert error.value.code == "invalid_direction"
    assert responses.calls == []


def test_empty_text_is_rejected() -> None:
    with pytest.raises(TranslationServiceError) as error:
        prepare_translation_text("   \n  ", 12000)
    assert error.value.code == "empty_text"


def test_too_long_text_is_rejected() -> None:
    with pytest.raises(TranslationServiceError) as error:
        prepare_translation_text("a" * (DEFAULT_MAX_TRANSLATION_CHARS + 1), DEFAULT_MAX_TRANSLATION_CHARS)
    assert error.value.code == "text_too_long"


def test_prepare_text_trims_only_edges() -> None:
    assert prepare_translation_text("  hello   world\n", 12000) == "hello   world"


def test_configured_text_model_default() -> None:
    assert DEFAULT_TEXT_MODEL == "gpt-5.6-luna"
    assert DEFAULT_MAX_TRANSLATION_CHARS == 12000


def test_successful_translation_uses_responses_api(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = _FakeResponses(result=SimpleNamespace(output_text="ok"))
    client = _FakeClient(responses)

    def fail_real_client() -> None:
        raise AssertionError("real OpenAI client must not be used in tests")

    monkeypatch.setattr(
        "app.services.translation_service.get_openai_client",
        fail_real_client,
    )

    result = asyncio.run(
        translate_text(
            "  sample  ",
            "ru",
            "en",
            client=client,
            model=DEFAULT_TEXT_MODEL,
            max_chars=DEFAULT_MAX_TRANSLATION_CHARS,
        )
    )

    assert result == "ok"
    assert len(responses.calls) == 1
    call = responses.calls[0]
    assert call["model"] == DEFAULT_TEXT_MODEL
    assert call["store"] is False
    assert call["input"] == "sample"
    assert "Russian" in str(call["instructions"])
    assert "English" in str(call["instructions"])


def test_empty_translation_response() -> None:
    client = _FakeClient(_FakeResponses(result=SimpleNamespace(output_text="   ")))
    with pytest.raises(TranslationServiceError) as error:
        asyncio.run(
            translate_text(
                "sample",
                "en",
                "it",
                client=client,
                model=DEFAULT_TEXT_MODEL,
                max_chars=12000,
            )
        )
    assert error.value.code == "empty_translation"


def test_translation_api_error() -> None:
    client = _FakeClient(_FakeResponses(error=AuthenticationError("denied")))
    with pytest.raises(TranslationServiceError) as error:
        asyncio.run(
            translate_text(
                "sample",
                "it",
                "ru",
                client=client,
                model=DEFAULT_TEXT_MODEL,
                max_chars=12000,
            )
        )
    assert error.value.code == "invalid_api_key"


def test_translation_timeout() -> None:
    client = _FakeClient(_FakeResponses(error=APITimeoutError("timeout")))
    with pytest.raises(TranslationServiceError) as error:
        asyncio.run(
            translate_text(
                "sample",
                "en",
                "ru",
                client=client,
                model=DEFAULT_TEXT_MODEL,
                max_chars=12000,
            )
        )
    assert error.value.code == "timeout"


def test_transcription_target_languages() -> None:
    assert target_languages_for("ru") == ("en", "it")
    assert target_languages_for("en") == ("ru", "it")
    assert target_languages_for("it") == ("ru", "en")
