"""Tests for key-point extraction with mocked Responses structured outputs."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.config import (
    DEFAULT_MAX_SUMMARY_CHARS,
    DEFAULT_MIN_SUMMARY_CHARS,
    DEFAULT_SUMMARY_MAX_POINTS,
    DEFAULT_SUMMARY_MIN_POINTS,
    DEFAULT_TEXT_MODEL,
)
from app.locales.translator import is_supported_language
from app.services.summary_service import (
    SummaryResult,
    SummaryServiceError,
    create_document_summary,
    create_summary,
    format_numbered_points,
    normalize_points,
    parse_numbered_points,
    prepare_summary_text,
    translate_summary_points,
)

SAMPLE_TEXT = "This sample source text is long enough for key point extraction tests."


class _FakeResponses:
    def __init__(self, result: object | None = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[dict[str, object]] = []

    async def parse(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


class _FakeClient:
    def __init__(self, responses: _FakeResponses) -> None:
        self.responses = responses


class APITimeoutError(Exception):
    """Name-compatible stand-in for openai.APITimeoutError."""


def _parsed(points: object) -> SimpleNamespace:
    return SimpleNamespace(output_parsed=SimpleNamespace(points=points))


def test_supported_summary_languages() -> None:
    assert is_supported_language("ru")
    assert is_supported_language("en")
    assert is_supported_language("it")
    assert not is_supported_language("fr")


def test_short_text_is_rejected() -> None:
    with pytest.raises(SummaryServiceError) as error:
        prepare_summary_text("short", DEFAULT_MIN_SUMMARY_CHARS, DEFAULT_MAX_SUMMARY_CHARS)
    assert error.value.code == "text_too_short"


def test_long_text_is_rejected() -> None:
    with pytest.raises(SummaryServiceError) as error:
        prepare_summary_text(
            "a" * (DEFAULT_MAX_SUMMARY_CHARS + 1),
            DEFAULT_MIN_SUMMARY_CHARS,
            DEFAULT_MAX_SUMMARY_CHARS,
        )
    assert error.value.code == "text_too_long"


def test_normalize_three_and_seven_points() -> None:
    three = normalize_points(["One", "Two", "Three"], 3, 7)
    assert three == ["One", "Two", "Three"]
    seven = normalize_points([f"Point {index}" for index in range(1, 8)], 3, 7)
    assert len(seven) == 7


def test_empty_list_is_rejected() -> None:
    with pytest.raises(SummaryServiceError) as error:
        normalize_points([], 3, 7)
    assert error.value.code == "too_few_points"


def test_too_few_and_too_many_points() -> None:
    with pytest.raises(SummaryServiceError) as error:
        normalize_points(["One", "Two"], 3, 7)
    assert error.value.code == "too_few_points"
    with pytest.raises(SummaryServiceError) as error:
        normalize_points([f"Point {index}" for index in range(8)], 3, 7)
    assert error.value.code == "too_many_points"


def test_empty_points_are_rejected() -> None:
    with pytest.raises(SummaryServiceError) as error:
        normalize_points(["One", "  ", "Three"], 3, 7)
    assert error.value.code == "empty_points"


def test_duplicate_points_are_removed() -> None:
    points = normalize_points(["Alpha", "Beta", "alpha", "Gamma"], 3, 7)
    assert points == ["Alpha", "Beta", "Gamma"]


def test_configured_summary_defaults() -> None:
    assert DEFAULT_TEXT_MODEL == "gpt-5.6-luna"
    assert DEFAULT_SUMMARY_MIN_POINTS == 3
    assert DEFAULT_SUMMARY_MAX_POINTS == 7
    assert DEFAULT_MIN_SUMMARY_CHARS == 40
    assert DEFAULT_MAX_SUMMARY_CHARS == 12000


def test_successful_structured_output(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = _FakeResponses(
        result=_parsed(["First fact 12", "Second fact", "Third fact"])
    )
    client = _FakeClient(responses)

    def fail_real_client() -> None:
        raise AssertionError("real OpenAI client must not be used in tests")

    monkeypatch.setattr("app.services.summary_service.get_openai_client", fail_real_client)

    points = asyncio.run(
        create_summary(
            SAMPLE_TEXT,
            "en",
            3,
            7,
            client=client,
            model=DEFAULT_TEXT_MODEL,
            min_chars=DEFAULT_MIN_SUMMARY_CHARS,
            max_chars=DEFAULT_MAX_SUMMARY_CHARS,
        )
    )
    assert points == ["First fact 12", "Second fact", "Third fact"]
    assert len(responses.calls) == 1
    call = responses.calls[0]
    assert call["model"] == DEFAULT_TEXT_MODEL
    assert call["store"] is False
    assert call["text_format"] is SummaryResult
    assert call["input"] == SAMPLE_TEXT


def test_create_summary_from_plain_text() -> None:
    client = _FakeClient(_FakeResponses(result=_parsed(["A", "B", "C"])))
    points = asyncio.run(
        create_summary(
            SAMPLE_TEXT,
            "ru",
            3,
            7,
            client=client,
            model=DEFAULT_TEXT_MODEL,
            min_chars=40,
            max_chars=12000,
        )
    )
    assert points == ["A", "B", "C"]


def test_invalid_structured_output() -> None:
    client = _FakeClient(_FakeResponses(result=SimpleNamespace(output_parsed=None)))
    with pytest.raises(SummaryServiceError) as error:
        asyncio.run(
            create_summary(
                SAMPLE_TEXT,
                "it",
                3,
                7,
                client=client,
                model=DEFAULT_TEXT_MODEL,
                min_chars=40,
                max_chars=12000,
            )
        )
    assert error.value.code == "invalid_summary"


def test_translate_summary_keeps_count_and_order(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_translate(
        text: str,
        source_language: str,
        target_language: str,
        **_kwargs: object,
    ) -> str:
        assert source_language == "en"
        assert target_language == "ru"
        return "1. Uno\n2. Due\n3. Tre"

    monkeypatch.setattr("app.services.summary_service.translate_text", fake_translate)
    points = asyncio.run(
        translate_summary_points(
            ["One", "Two", "Three"],
            "en",
            "ru",
            client=object(),  # type: ignore[arg-type]
            model=DEFAULT_TEXT_MODEL,
            max_chars=12000,
        )
    )
    assert points == ["Uno", "Due", "Tre"]
    assert len(points) == 3


def test_format_and_parse_numbered_points() -> None:
    formatted = format_numbered_points(["Alpha", "Beta 100", "Gamma"])
    assert formatted.splitlines()[0].startswith("1. ")
    assert parse_numbered_points(formatted, expected=3) == ["Alpha", "Beta 100", "Gamma"]
    assert "1." not in parse_numbered_points(formatted, expected=3)[0]


def test_summary_timeout() -> None:
    client = _FakeClient(_FakeResponses(error=APITimeoutError("timeout")))
    with pytest.raises(SummaryServiceError) as error:
        asyncio.run(
            create_summary(
                SAMPLE_TEXT,
                "en",
                3,
                7,
                client=client,
                model=DEFAULT_TEXT_MODEL,
                min_chars=40,
                max_chars=12000,
            )
        )
    assert error.value.code == "timeout"


def _run_summary(points: object) -> list[str]:
    client = _FakeClient(_FakeResponses(result=_parsed(points)))
    return asyncio.run(
        create_summary(
            SAMPLE_TEXT,
            "en",
            3,
            7,
            client=client,
            model=DEFAULT_TEXT_MODEL,
            min_chars=DEFAULT_MIN_SUMMARY_CHARS,
            max_chars=DEFAULT_MAX_SUMMARY_CHARS,
        )
    )


def test_create_summary_empty_list() -> None:
    with pytest.raises(SummaryServiceError) as error:
        _run_summary([])
    assert error.value.code == "too_few_points"


def test_create_summary_too_few_and_too_many_points() -> None:
    with pytest.raises(SummaryServiceError) as error:
        _run_summary(["One", "Two"])
    assert error.value.code == "too_few_points"
    with pytest.raises(SummaryServiceError) as error:
        _run_summary([f"Point {index}" for index in range(8)])
    assert error.value.code == "too_many_points"


def test_create_summary_empty_points() -> None:
    with pytest.raises(SummaryServiceError) as error:
        _run_summary(["One", "  ", "Three"])
    assert error.value.code == "empty_points"


def test_create_summary_removes_duplicates() -> None:
    assert _run_summary(["Alpha", "Beta", "alpha", "Gamma"]) == ["Alpha", "Beta", "Gamma"]


def test_create_summary_keeps_numbers_and_order() -> None:
    points = _run_summary(
        ["Invoice 42 was issued", "The date is 12.05.2026", "The total is 100 EUR"]
    )
    assert points == [
        "Invoice 42 was issued",
        "The date is 12.05.2026",
        "The total is 100 EUR",
    ]


def test_create_summary_seven_points() -> None:
    source = [f"Independent point {index}" for index in range(1, 8)]
    assert _run_summary(source) == source


def test_unsupported_summary_language() -> None:
    client = _FakeClient(_FakeResponses(result=_parsed(["A", "B", "C"])))
    with pytest.raises(SummaryServiceError) as error:
        asyncio.run(
            create_summary(
                SAMPLE_TEXT,
                "fr",
                3,
                7,
                client=client,
                model=DEFAULT_TEXT_MODEL,
                min_chars=40,
                max_chars=12000,
            )
        )
    assert error.value.code == "unsupported_language"
    assert not client.responses.calls


def test_document_summary_single_chunk_uses_create_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    async def fake_create_summary(
        text: str,
        language: str,
        min_points: int,
        max_points: int,
        **_kwargs: object,
    ) -> list[str]:
        calls.append(text)
        return ["One point from document", "Two point from document", "Three point from document"]

    monkeypatch.setattr("app.services.summary_service.create_summary", fake_create_summary)
    monkeypatch.setattr(
        "app.services.summary_service.get_openai_client",
        lambda: (_ for _ in ()).throw(AssertionError("real OpenAI client must not be used")),
    )
    points = asyncio.run(
        create_document_summary(
            SAMPLE_TEXT,
            "en",
            3,
            7,
            chunk_chars=12000,
            max_chunks=20,
            max_document_chars=100000,
            min_chars=40,
            max_chars=12000,
            client=object(),  # type: ignore[arg-type]
            model=DEFAULT_TEXT_MODEL,
        )
    )
    assert points == [
        "One point from document",
        "Two point from document",
        "Three point from document",
    ]
    assert len(calls) == 1


def test_document_summary_merges_intermediate_points(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    async def fake_create_summary(
        text: str,
        language: str,
        min_points: int,
        max_points: int,
        **_kwargs: object,
    ) -> list[str]:
        calls.append(text)
        if len(calls) <= 2:
            marker = f"Chunk{len(calls)}"
            return [
                f"{marker} first independent fact",
                f"{marker} second independent fact",
                f"{marker} third independent fact",
            ]
        return [
            "Merged first independent fact",
            "Merged second independent fact",
            "Merged third independent fact",
        ]

    monkeypatch.setattr("app.services.summary_service.create_summary", fake_create_summary)
    part_one = ("alpha " * 25).strip()
    part_two = ("bravo " * 25).strip()
    points = asyncio.run(
        create_document_summary(
            f"{part_one}\n\n{part_two}",
            "en",
            3,
            7,
            chunk_chars=max(len(part_one), len(part_two)) + 5,
            max_chunks=20,
            max_document_chars=100000,
            min_chars=40,
            max_chars=12000,
            client=object(),  # type: ignore[arg-type]
            model=DEFAULT_TEXT_MODEL,
        )
    )
    assert len(calls) == 3
    assert points == [
        "Merged first independent fact",
        "Merged second independent fact",
        "Merged third independent fact",
    ]


def test_document_summary_rejects_too_long_source() -> None:
    with pytest.raises(SummaryServiceError) as error:
        asyncio.run(
            create_document_summary(
                "x" * 50,
                "en",
                3,
                7,
                chunk_chars=40,
                max_chunks=20,
                max_document_chars=20,
                min_chars=40,
                max_chars=12000,
                client=object(),  # type: ignore[arg-type]
                model=DEFAULT_TEXT_MODEL,
            )
        )
    assert error.value.code == "document_too_long"
