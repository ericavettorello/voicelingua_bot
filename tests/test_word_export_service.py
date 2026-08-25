"""Local Word export tests; no OpenAI or Telegram requests."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from docx import Document

from app.services.word_export_service import (
    WordExportError,
    create_summary_docx,
    summary_docx_filename,
)


@pytest.mark.parametrize(
    ("language", "title", "points"),
    [
        ("ru", "Основные тезисы", ["Первый тезис", "Второй тезис", "Третий тезис"]),
        ("en", "Key Points", ["First point", "Second point", "Third point"]),
        (
            "it",
            "Punti chiave",
            ["È un punto importante", "L’attività è pronta", "Perché funziona"],
        ),
    ],
)
def test_create_localized_summary_docx(
    tmp_path: Path,
    language: str,
    title: str,
    points: list[str],
) -> None:
    path = tmp_path / summary_docx_filename(language)
    result = create_summary_docx(
        points,
        language,
        "text",
        path,
        created_at=datetime(2026, 8, 25, 17, 30, tzinfo=timezone.utc),
    )

    assert result == path
    opened = Document(str(path))
    assert opened.paragraphs[0].text == title
    metadata = opened.paragraphs[1].text
    assert "2026-08-25 17:30" in metadata
    assert "text" in metadata or "текст" in metadata or "testo" in metadata
    numbered = [
        paragraph
        for paragraph in opened.paragraphs
        if str(getattr(paragraph.style, "name", "")) == "List Number"
    ]
    assert len(numbered) == len(points)
    assert [paragraph.text for paragraph in numbered] == points
    assert all(paragraph.text for paragraph in numbered)
    assert len(opened.sections) == 1
    assert "<w:br w:type=\"page\"" not in opened._element.xml
    assert path.stat().st_size > 0


def test_cyrillic_and_italian_characters_round_trip(tmp_path: Path) -> None:
    ru_path = create_summary_docx(
        ["Кириллица: ёж, съёмка, язык"],
        "ru",
        "audio",
        tmp_path / "key_points_ru.docx",
    )
    it_path = create_summary_docx(
        ["Italiano: perché, più, città, l’attività"],
        "it",
        "document",
        tmp_path / "key_points_it.docx",
    )
    assert "Кириллица: ёж, съёмка, язык" in "\n".join(
        paragraph.text for paragraph in Document(str(ru_path)).paragraphs
    )
    assert "Italiano: perché, più, città, l’attività" in "\n".join(
        paragraph.text for paragraph in Document(str(it_path)).paragraphs
    )


@pytest.mark.parametrize("points", [[], [""], ["   "], ["Valid", ""]])
def test_empty_or_partial_empty_points_rejected(tmp_path: Path, points: list[str]) -> None:
    with pytest.raises(WordExportError) as error:
        create_summary_docx(points, "en", "text", tmp_path / "key_points_en.docx")
    assert error.value.args[0] == "empty_points"


def test_safe_filename_has_no_user_or_content_data() -> None:
    assert summary_docx_filename("ru") == "key_points_ru.docx"
    assert summary_docx_filename("en") == "key_points_en.docx"
    assert summary_docx_filename("it") == "key_points_it.docx"
    for language in ("ru", "en", "it"):
        filename = summary_docx_filename(language)
        assert "123456789" not in filename
        assert "username" not in filename


def test_export_contains_only_summary_metadata_and_points(tmp_path: Path) -> None:
    path = create_summary_docx(
        ["Only the first key point", "Only the second key point"],
        "en",
        "translation",
        tmp_path / "key_points_en.docx",
    )
    text = "\n".join(paragraph.text for paragraph in Document(str(path)).paragraphs)
    assert "Only the first key point" in text
    assert "Only the second key point" in text
    assert "987654321" not in text
    assert "@private_user" not in text
    assert "FULL SOURCE TEXT MUST NOT APPEAR" not in text
    assert "operation_id" not in text
    assert "gpt-" not in text
