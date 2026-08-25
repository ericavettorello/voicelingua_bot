"""Create local DOCX exports for key points without external services."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

SUPPORTED_LANGUAGES = frozenset({"ru", "en", "it"})

_TITLES = {
    "ru": "Основные тезисы",
    "en": "Key Points",
    "it": "Punti chiave",
}

_LANGUAGE_NAMES = {
    "ru": "Русский",
    "en": "English",
    "it": "Italiano",
}

_LABELS = {
    "ru": {"date": "Дата и время", "language": "Язык", "source": "Источник"},
    "en": {"date": "Date and time", "language": "Language", "source": "Source"},
    "it": {"date": "Data e ora", "language": "Lingua", "source": "Fonte"},
}

_SOURCE_NAMES = {
    "ru": {
        "text": "текст",
        "audio": "аудио",
        "document": "документ",
        "translation": "перевод",
    },
    "en": {
        "text": "text",
        "audio": "audio",
        "document": "document",
        "translation": "translation",
    },
    "it": {
        "text": "testo",
        "audio": "audio",
        "document": "documento",
        "translation": "traduzione",
    },
}


class WordExportError(ValueError):
    """Raised when safe DOCX export input is invalid."""


def summary_docx_filename(language: str) -> str:
    """Return a predictable filename containing no user or content data."""
    if language not in SUPPORTED_LANGUAGES:
        raise WordExportError("unsupported_language")
    return f"key_points_{language}.docx"


def _set_font(run: object, *, size: int, bold: bool = False) -> None:
    font = run.font
    font.name = "Arial"
    font.size = Pt(size)
    font.bold = bold
    run_properties = run._element.get_or_add_rPr()
    fonts = run_properties.get_or_add_rFonts()
    fonts.set(qn("w:ascii"), "Arial")
    fonts.set(qn("w:hAnsi"), "Arial")
    fonts.set(qn("w:eastAsia"), "Arial")
    fonts.set(qn("w:cs"), "Arial")


def create_summary_docx(
    points: list[str],
    language: str,
    source_type: str | None,
    output_path: Path,
    *,
    created_at: datetime | None = None,
) -> Path:
    """Create a clean A4 Word document containing numbered key points."""
    cleaned = [item.strip() for item in points if isinstance(item, str) and item.strip()]
    if not cleaned or len(cleaned) != len(points):
        raise WordExportError("empty_points")
    if language not in SUPPORTED_LANGUAGES:
        raise WordExportError("unsupported_language")

    destination = Path(output_path)
    if destination.suffix.lower() != ".docx":
        raise WordExportError("invalid_output_path")
    destination.parent.mkdir(parents=True, exist_ok=True)

    document = Document()
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(2.54)
    section.right_margin = Cm(2.54)

    normal = document.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(11)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_format = title.paragraph_format
    title_format.space_after = Pt(12)
    title_format.keep_with_next = True
    _set_font(title.add_run(_TITLES[language]), size=17, bold=True)

    labels = _LABELS[language]
    source_name = _SOURCE_NAMES[language].get(source_type or "", "—")
    timestamp = (created_at or datetime.now().astimezone()).strftime("%Y-%m-%d %H:%M")
    metadata = (
        f"{labels['date']}: {timestamp}\n"
        f"{labels['language']}: {_LANGUAGE_NAMES[language]}\n"
        f"{labels['source']}: {source_name}"
    )
    meta_paragraph = document.add_paragraph()
    meta_paragraph.paragraph_format.space_after = Pt(12)
    for index, line in enumerate(metadata.splitlines()):
        if index:
            meta_paragraph.add_run().add_break()
        _set_font(meta_paragraph.add_run(line), size=10)

    for point in cleaned:
        paragraph = document.add_paragraph(style="List Number")
        paragraph.paragraph_format.space_after = Pt(6)
        paragraph.paragraph_format.line_spacing = 1.15
        paragraph.paragraph_format.keep_together = True
        _set_font(paragraph.add_run(point), size=11)

    document.save(str(destination))
    if not destination.is_file() or destination.stat().st_size == 0:
        raise WordExportError("docx_creation_failed")
    return destination
