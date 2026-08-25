"""Tests for local document text extraction without OpenAI."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfReader, PdfWriter

from app.config import (
    DEFAULT_DOCUMENT_CHUNK_CHARS,
    DEFAULT_MAX_DOCUMENT_CHARS,
    DEFAULT_MAX_DOCUMENT_CHUNKS,
    DEFAULT_MAX_DOCUMENT_PAGES,
    DEFAULT_MAX_DOCUMENT_SIZE_MB,
    DEFAULT_MIN_DOCUMENT_TEXT_CHARS,
)
from app.locales.translator import get_text
from app.services.document_service import (
    DocumentLimits,
    DocumentProcessingError,
    detect_document_language,
    detect_kind_from_bytes,
    document_workdir,
    exceeds_document_size,
    extract_docx_text,
    extract_pdf_text,
    extract_text,
    extract_txt_text,
    is_legacy_word_doc,
    max_document_size_bytes,
    normalize_extracted_text,
    split_document_text,
    validate_document,
)


def _limits(**overrides: int) -> DocumentLimits:
    values = {
        "max_size_bytes": max_document_size_bytes(DEFAULT_MAX_DOCUMENT_SIZE_MB),
        "max_pages": DEFAULT_MAX_DOCUMENT_PAGES,
        "max_chars": DEFAULT_MAX_DOCUMENT_CHARS,
        "min_text_chars": DEFAULT_MIN_DOCUMENT_TEXT_CHARS,
        "chunk_chars": DEFAULT_DOCUMENT_CHUNK_CHARS,
        "max_chunks": DEFAULT_MAX_DOCUMENT_CHUNKS,
    }
    values.update(overrides)
    return DocumentLimits(**values)


def _escape_pdf(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[str]) -> bytes:
    """Build a minimal PDF with a text layer on each page."""
    count = len(pages)
    font_id = 3
    page_ids = list(range(4, 4 + count))
    content_ids = list(range(4 + count, 4 + 2 * count))
    bodies: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: f"<< /Type /Pages /Kids [{' '.join(f'{item} 0 R' for item in page_ids)}] /Count {count} >>".encode(),
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    for page_id, content_id, text in zip(page_ids, content_ids, pages, strict=True):
        stream = f"BT /F1 12 Tf 50 700 Td ({_escape_pdf(text)}) Tj ET".encode("latin-1")
        bodies[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        )
        bodies[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>"
        ).encode("ascii")

    output = bytearray(b"%PDF-1.4\n")
    offsets = {0: 0}
    max_id = 3 + 2 * count
    for obj_id in range(1, max_id + 1):
        offsets[obj_id] = len(output)
        output.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        output.extend(bodies[obj_id])
        output.extend(b"\nendobj\n")
    xref_pos = len(output)
    output.extend(f"xref\n0 {max_id + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, max_id + 1):
        output.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode("ascii"))
    output.extend(
        (
            f"trailer << /Size {max_id + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(output)


def _write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def test_configured_document_defaults() -> None:
    assert DEFAULT_MAX_DOCUMENT_SIZE_MB == 10
    assert DEFAULT_MAX_DOCUMENT_PAGES == 100
    assert DEFAULT_MAX_DOCUMENT_CHARS == 100000
    assert DEFAULT_DOCUMENT_CHUNK_CHARS == 10000
    assert DEFAULT_MAX_DOCUMENT_CHUNKS == 20
    assert DEFAULT_MIN_DOCUMENT_TEXT_CHARS == 40


def test_extract_pdf_with_text_layer(tmp_path: Path) -> None:
    path = _write(tmp_path / "note.pdf", make_pdf(["Hello from the first page of this document."]))
    text, pages = extract_pdf_text(path, _limits())
    assert pages == 1
    assert "Hello from the first page" in text


def test_extract_multipage_pdf_keeps_order(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "multi.pdf",
        make_pdf(["PAGEONE unique marker", "PAGETWO unique marker"]),
    )
    text, pages = extract_pdf_text(path, _limits())
    assert pages == 2
    assert text.find("PAGEONE") < text.find("PAGETWO")


def test_pdf_without_text_is_scanned(tmp_path: Path) -> None:
    path = _write(tmp_path / "blank.pdf", make_pdf(["", ""]))
    with pytest.raises(DocumentProcessingError) as error:
        extract_text(path, "pdf", _limits())
    assert error.value.code == "pdf_scanned"


def test_corrupt_pdf(tmp_path: Path) -> None:
    path = _write(tmp_path / "bad.pdf", b"%PDF-1.4\nthis is not a valid file")
    with pytest.raises(DocumentProcessingError) as error:
        extract_pdf_text(path, _limits())
    assert error.value.code == "file_corrupt"


def test_encrypted_pdf(tmp_path: Path) -> None:
    reader = PdfReader(io.BytesIO(make_pdf(["Hidden protected contents in this file."])))
    writer = PdfWriter()
    writer.add_page(reader.pages[0])
    writer.encrypt("secret-password")
    buffer = io.BytesIO()
    writer.write(buffer)
    path = _write(tmp_path / "locked.pdf", buffer.getvalue())
    with pytest.raises(DocumentProcessingError) as error:
        extract_pdf_text(path, _limits())
    assert error.value.code == "pdf_encrypted"


def test_extract_docx_paragraphs(tmp_path: Path) -> None:
    document = Document()
    document.add_paragraph("First paragraph of the sample document.")
    document.add_paragraph("Second paragraph with extra details.")
    path = tmp_path / "note.docx"
    document.save(path)
    text = extract_docx_text(path)
    assert "First paragraph of the sample document." in text
    assert "Second paragraph with extra details." in text
    assert text.find("First") < text.find("Second")


def test_extract_docx_table_text(tmp_path: Path) -> None:
    document = Document()
    document.add_paragraph("Intro paragraph before the table.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Alpha cell"
    table.cell(0, 1).text = "Beta cell"
    path = tmp_path / "table.docx"
    document.save(path)
    text = extract_docx_text(path)
    assert "Intro paragraph before the table." in text
    assert "Alpha cell" in text
    assert "Beta cell" in text
    assert text.find("Intro") < text.find("Alpha")


def test_corrupt_docx(tmp_path: Path) -> None:
    path = _write(tmp_path / "bad.docx", b"PK\x03\x04not-a-real-office-file")
    with pytest.raises(DocumentProcessingError) as error:
        extract_docx_text(path)
    assert error.value.code == "docx_unreadable"


def test_txt_utf8(tmp_path: Path) -> None:
    path = tmp_path / "note.txt"
    path.write_text("This UTF-8 file is long enough for document tests.", encoding="utf-8")
    assert "UTF-8 file" in extract_txt_text(path)


def test_txt_utf8_sig(tmp_path: Path) -> None:
    path = tmp_path / "bom.txt"
    path.write_text("This UTF-8-SIG file is long enough for tests.", encoding="utf-8-sig")
    text = extract_txt_text(path)
    assert not text.startswith("\ufeff")
    assert "UTF-8-SIG file" in text


def test_txt_windows_1251(tmp_path: Path) -> None:
    path = tmp_path / "ru.txt"
    payload = "Это достаточно длинный текст на русском языке для проверки."
    path.write_bytes(payload.encode("cp1251"))
    assert "русском" in extract_txt_text(path)


def test_empty_txt(tmp_path: Path) -> None:
    path = _write(tmp_path / "empty.txt", b"")
    with pytest.raises(DocumentProcessingError) as error:
        validate_document(
            filename="empty.txt",
            mime_type="text/plain",
            file_size=0,
            content=b"",
            limits=_limits(),
        )
    assert error.value.code == "file_corrupt"
    nonempty = tmp_path / "spaces.txt"
    nonempty.write_text("   \n\n", encoding="utf-8")
    with pytest.raises(DocumentProcessingError) as error:
        extract_text(nonempty, "txt", _limits())
    assert error.value.code == "no_text"


def test_legacy_word_doc_is_detected() -> None:
    assert is_legacy_word_doc("letter.doc", "application/msword") is True
    assert is_legacy_word_doc("letter.DOC", None) is True
    assert is_legacy_word_doc(
        "notes.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ) is False
    assert is_legacy_word_doc("notes.txt", "text/plain") is False


def test_unsupported_extension() -> None:
    with pytest.raises(DocumentProcessingError) as error:
        validate_document(
            filename="slides.pptx",
            mime_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            file_size=12,
            content=b"not-a-supported-file",
            limits=_limits(),
        )
    assert error.value.code == "unsupported_format"


def test_extension_does_not_match_content() -> None:
    with pytest.raises(DocumentProcessingError) as error:
        validate_document(
            filename="note.docx",
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            file_size=80,
            content=make_pdf(["Mismatch between name and contents of this file."]),
            limits=_limits(),
        )
    assert error.value.code == "content_mismatch"


def test_size_limit() -> None:
    assert max_document_size_bytes(10) == 10 * 1024 * 1024
    assert exceeds_document_size(10 * 1024 * 1024, 10) is False
    assert exceeds_document_size(10 * 1024 * 1024 + 1, 10) is True
    with pytest.raises(DocumentProcessingError) as error:
        validate_document(
            filename="note.txt",
            mime_type="text/plain",
            file_size=100,
            content=b"hello",
            limits=_limits(max_size_bytes=4),
        )
    assert error.value.code == "file_too_large"


def test_too_many_pdf_pages(tmp_path: Path) -> None:
    path = _write(tmp_path / "long.pdf", make_pdf(["page one text", "page two text"]))
    with pytest.raises(DocumentProcessingError) as error:
        extract_pdf_text(path, _limits(max_pages=1))
    assert error.value.code == "too_many_pages"


def test_normalize_extracted_text() -> None:
    raw = "Hello    world\n\n\n\nNext   paragraph\n"
    cleaned = normalize_extracted_text(raw)
    assert cleaned == "Hello world\n\nNext paragraph"


def test_split_long_text_keeps_paragraphs() -> None:
    first = "A" * 40
    second = "B" * 40
    chunks = split_document_text(f"{first}\n\n{second}", chunk_chars=50, min_chunk_chars=10)
    assert chunks == [first, second]


def test_split_respects_max_chunks_via_extract(tmp_path: Path) -> None:
    paragraphs = [f"Paragraph number {index} " + ("word " * 20) for index in range(6)]
    path = tmp_path / "long.txt"
    path.write_text("\n\n".join(paragraphs), encoding="utf-8")
    with pytest.raises(DocumentProcessingError) as error:
        extract_text(
            path,
            "txt",
            _limits(chunk_chars=80, max_chunks=2, min_text_chars=40),
        )
    assert error.value.code == "too_many_chunks"


def test_detect_ru_en_it_languages() -> None:
    russian = (
        "Это достаточно длинный русский текст, чтобы можно было уверенно определить язык. "
        "В документе есть факты, даты и числа для проверки."
    )
    english = (
        "This is a sufficiently long English document with the facts and the dates "
        "that are needed to detect the language of the text."
    )
    italian = (
        "Questo è un documento italiano abbastanza lungo per la verifica della lingua. "
        "Nel testo ci sono fatti, date e numeri importanti per il progetto."
    )
    assert detect_document_language(russian) == "ru"
    assert detect_document_language(english) == "en"
    assert detect_document_language(italian) == "it"
    assert detect_document_language("Bonjour ceci est un texte francais tres long avec beaucoup de mots.") is None


def test_document_locales_exist() -> None:
    for language in ("ru", "en", "it"):
        assert get_text("choose_summary_source", language)
        assert get_text("error_pdf_scanned", language)
        assert get_text("btn_summary_send_document", language)


def test_document_workdir_is_removed() -> None:
    with document_workdir() as directory:
        sample = directory / "note.txt"
        sample.write_text("abc", encoding="utf-8")
        assert sample.exists()
        saved = directory
    assert saved.exists() is False


def test_pdf_magic_detection() -> None:
    assert detect_kind_from_bytes(make_pdf(["Hello there from a small pdf file."])) == "pdf"
    assert detect_kind_from_bytes(b"plain text without a signature") is None
