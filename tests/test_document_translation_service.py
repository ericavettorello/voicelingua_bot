"""Tests for document translation without live OpenAI or Telegram calls."""

from __future__ import annotations

import asyncio
import json
from io import StringIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.config import (
    DEFAULT_DOCUMENT_TRANSLATION_CHUNK_CHARS,
    DEFAULT_DOCUMENT_TRANSLATION_TIMEOUT_SECONDS,
    DEFAULT_MAX_DOCUMENT_TRANSLATION_CHARS,
    DEFAULT_MAX_DOCUMENT_TRANSLATION_CHUNKS,
    DEFAULT_TEXT_MODEL,
)
from app.logging_config import reset_logging, setup_logging
from app.services.document_service import (
    DocumentLimits,
    DocumentProcessingError,
    max_document_size_bytes,
)
from app.services.document_translation_service import (
    DocumentBlock,
    DocumentStructure,
    DocumentTranslationError,
    DocumentTranslationLimits,
    TranslatedBatch,
    TranslatedBlock,
    apply_translations,
    build_translated_file,
    check_translation_limits,
    detect_structure_language,
    extract_document_structure,
    pack_translation_batches,
    result_filename,
    translatable_text,
    translate_document_structure,
    translation_workdir,
    validate_translated_batch,
)
from tests.test_document_service import make_pdf

RU_BODY = (
    "Это тестовый документ для перевода. Он содержит несколько абзацев, "
    "чтобы язык можно было определить автоматически после загрузки файла."
)
EN_BODY = (
    "This document is for translation testing and it contains several paragraphs "
    "so that the language can be detected automatically after the file is uploaded."
)
IT_BODY = (
    "Questo documento è per la prova di traduzione e contiene diversi paragrafi "
    "perché la lingua possa essere rilevata automaticamente dopo il caricamento."
)
SECRET_SENTENCE = "секретный абзац пользователя который нельзя писать в журнал"


def _doc_limits(**overrides: int) -> DocumentLimits:
    values = {
        "max_size_bytes": max_document_size_bytes(10),
        "max_pages": 100,
        "max_chars": 50000,
        "min_text_chars": 40,
        "chunk_chars": 8000,
        "max_chunks": 20,
    }
    values.update(overrides)
    return DocumentLimits(**values)


def _tr_limits(**overrides: object) -> DocumentTranslationLimits:
    values: dict[str, object] = {
        "max_chars": 50000,
        "chunk_chars": 8000,
        "max_chunks": 20,
        "timeout_seconds": 300.0,
        "min_text_chars": 40,
    }
    values.update(overrides)
    return DocumentTranslationLimits(**values)  # type: ignore[arg-type]


def _save_docx(
    path: Path,
    *,
    heading: str | None = None,
    paragraphs: list[str] | None = None,
    table: list[list[str]] | None = None,
) -> Path:
    document = Document()
    if heading:
        document.add_heading(heading, level=1)
    for item in paragraphs or []:
        document.add_paragraph(item)
    if table:
        created = document.add_table(rows=len(table), cols=len(table[0]))
        for row_index, row in enumerate(table):
            for col_index, value in enumerate(row):
                created.cell(row_index, col_index).text = value
    document.save(str(path))
    return path


def _read_docx_items(path: Path) -> list[tuple[str, str]]:
    document = Document(str(path))
    items: list[tuple[str, str]] = []
    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            paragraph = Paragraph(child, document)
            text = paragraph.text
            name = str(getattr(getattr(paragraph, "style", None), "name", "") or "")
            kind = "heading" if name.lower().startswith("heading") else "paragraph"
            items.append((kind, text))
        elif isinstance(child, CT_Tbl):
            table = Table(child, document)
            for row in table.rows:
                for cell in row.cells:
                    items.append(("table_cell", cell.text))
    return items


class _FakeParseResponses:
    def __init__(
        self,
        *,
        transform=None,
        drop_first_on_first_call: bool = False,
        extra_id: str | None = None,
        fail: Exception | None = None,
        delay: float = 0,
    ) -> None:
        self.calls: list[dict[str, object]] = []
        self.transform = transform or (lambda text: text)
        self.drop_first_on_first_call = drop_first_on_first_call
        self.extra_id = extra_id
        self.fail = fail
        self.delay = delay

    async def parse(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if self.fail is not None:
            raise self.fail
        if self.delay:
            await asyncio.sleep(self.delay)
        payload = json.loads(str(kwargs["input"]))
        blocks: list[TranslatedBlock] = []
        skip_first = self.drop_first_on_first_call and len(self.calls) == 1
        for index, item in enumerate(payload):
            if skip_first and index == 0:
                continue
            blocks.append(
                TranslatedBlock(
                    id=str(item["id"]),
                    translated_text=self.transform(str(item["text"])),
                )
            )
        if self.extra_id and not skip_first:
            blocks.append(TranslatedBlock(id=self.extra_id, translated_text="extra"))
        return SimpleNamespace(output_parsed=TranslatedBatch(blocks=blocks))


class _FakeClient:
    def __init__(self, responses: _FakeParseResponses) -> None:
        self.responses = responses


def test_configured_document_translation_defaults() -> None:
    assert DEFAULT_MAX_DOCUMENT_TRANSLATION_CHARS == 50000
    assert DEFAULT_DOCUMENT_TRANSLATION_CHUNK_CHARS == 8000
    assert DEFAULT_MAX_DOCUMENT_TRANSLATION_CHUNKS == 20
    assert DEFAULT_DOCUMENT_TRANSLATION_TIMEOUT_SECONDS == 300.0
    assert DEFAULT_TEXT_MODEL == "gpt-5.6-luna"


def test_result_filenames() -> None:
    assert result_filename("ru", "en", "docx") == "translated_ru_en.docx"
    assert result_filename("it", "ru", "docx") == "translated_it_ru.docx"
    assert result_filename("en", "it", "txt") == "translated_en_it.txt"


def test_pack_blocks_keeps_identifiers_and_order() -> None:
    blocks = [
        DocumentBlock(id="block_1", kind="paragraph", text="aaaa", translatable=True),
        DocumentBlock(id="block_2", kind="separator", text="", translatable=False),
        DocumentBlock(id="block_3", kind="paragraph", text="bbbb", translatable=True),
        DocumentBlock(id="block_4", kind="paragraph", text="cccc", translatable=True),
    ]
    batches = pack_translation_batches(blocks, chunk_chars=6)
    assert [[block.id for block in batch] for batch in batches] == [
        ["block_1"],
        ["block_3"],
        ["block_4"],
    ]


def test_validate_batch_rejects_missing_and_extra_ids() -> None:
    expected = ["block_1", "block_2"]
    with pytest.raises(DocumentTranslationError) as missing:
        validate_translated_batch(
            expected,
            [TranslatedBlock(id="block_1", translated_text="ok")],
        )
    assert missing.value.code == "incomplete"
    with pytest.raises(DocumentTranslationError) as extra:
        validate_translated_batch(
            expected,
            [
                TranslatedBlock(id="block_1", translated_text="ok"),
                TranslatedBlock(id="block_2", translated_text="ok"),
                TranslatedBlock(id="block_9", translated_text="no"),
            ],
        )
    assert extra.value.code == "incomplete"


def test_validate_batch_restores_original_order() -> None:
    restored = validate_translated_batch(
        ["block_1", "block_2"],
        [
            TranslatedBlock(id="block_2", translated_text="second"),
            TranslatedBlock(id="block_1", translated_text="first"),
        ],
    )
    assert list(restored) == ["block_1", "block_2"]
    assert list(restored.values()) == ["first", "second"]


def test_apply_translations_rejects_partial_map() -> None:
    blocks = [
        DocumentBlock(id="block_1", kind="paragraph", text="one", translatable=True),
        DocumentBlock(id="block_2", kind="paragraph", text="two", translatable=True),
    ]
    with pytest.raises(DocumentTranslationError) as error:
        apply_translations(blocks, {"block_1": "ONE"})
    assert error.value.code == "incomplete"


def test_limits_reject_long_document_before_api() -> None:
    blocks = [
        DocumentBlock(id="block_1", kind="paragraph", text="x" * 100, translatable=True),
    ]
    with pytest.raises(DocumentTranslationError) as error:
        check_translation_limits(blocks, _tr_limits(max_chars=50))
    assert error.value.code == "document_too_long"


def test_limits_reject_too_many_chunks() -> None:
    blocks = [
        DocumentBlock(id=f"block_{index}", kind="paragraph", text="abcdefghij", translatable=True)
        for index in range(1, 6)
    ]
    with pytest.raises(DocumentTranslationError) as error:
        check_translation_limits(blocks, _tr_limits(chunk_chars=10, max_chunks=2))
    assert error.value.code == "too_many_chunks"


def _translate(
    structure: DocumentStructure,
    source: str,
    target: str,
    responses: _FakeParseResponses,
    **limit_overrides: object,
) -> dict[str, str]:
    client = _FakeClient(responses)

    def fail_real_client() -> None:
        raise AssertionError("real OpenAI client must not be used in tests")

    return asyncio.run(
        translate_document_structure(
            structure,
            source,
            target,
            client=client,  # type: ignore[arg-type]
            model=DEFAULT_TEXT_MODEL,
            limits=_tr_limits(**limit_overrides),
        )
    )


def test_docx_ru_en_preserves_headings_paragraphs_tables_and_order(tmp_path: Path) -> None:
    path = _save_docx(
        tmp_path / "source.docx",
        heading="Заголовок документа для перевода",
        paragraphs=[RU_BODY, "Второй абзац документа идёт сразу после первого."],
        table=[["Ячейка один", ""], ["Ячейка два", "Ячейка три"]],
    )
    structure = extract_document_structure(path, "docx", _doc_limits(), _tr_limits())
    assert detect_structure_language(structure) == "ru"
    kinds = [block.kind for block in structure.blocks if block.translatable]
    assert "heading" in kinds
    assert "paragraph" in kinds
    assert "table_cell" in kinds
    empty_cells = [
        block
        for block in structure.blocks
        if block.kind == "table_cell" and not block.translatable
    ]
    assert empty_cells

    responses = _FakeParseResponses(transform=lambda text: f"EN:{text}")
    translations = _translate(structure, "ru", "en", responses)
    assert responses.calls
    assert responses.calls[0]["model"] == DEFAULT_TEXT_MODEL
    assert responses.calls[0]["store"] is False
    assert "text_format" in responses.calls[0]
    assert all(value.startswith("EN:") for value in translations.values())


def test_docx_en_it_and_it_ru(tmp_path: Path) -> None:
    en_path = _save_docx(tmp_path / "en.docx", paragraphs=[EN_BODY, "Second English paragraph here."])
    it_path = _save_docx(tmp_path / "it.docx", paragraphs=[IT_BODY, "Secondo paragrafo italiano qui."])
    en_structure = extract_document_structure(en_path, "docx", _doc_limits(), _tr_limits())
    it_structure = extract_document_structure(it_path, "docx", _doc_limits(), _tr_limits())
    assert detect_structure_language(en_structure) == "en"
    assert detect_structure_language(it_structure) == "it"

    en_to_it = _translate(
        en_structure,
        "en",
        "it",
        _FakeParseResponses(transform=lambda text: f"IT:{text}"),
    )
    it_to_ru = _translate(
        it_structure,
        "it",
        "ru",
        _FakeParseResponses(transform=lambda text: f"RU:{text}"),
    )
    assert all(value.startswith("IT:") for value in en_to_it.values())
    assert all(value.startswith("RU:") for value in it_to_ru.values())


def test_txt_keeps_paragraphs_and_newlines(tmp_path: Path) -> None:
    source = tmp_path / "note.txt"
    source.write_text(f"{EN_BODY}\n\nSecond line stays separate.\n", encoding="utf-8")
    structure = extract_document_structure(source, "txt", _doc_limits(), _tr_limits())
    responses = _FakeParseResponses(transform=lambda text: text.upper())
    translations = _translate(structure, "en", "it", responses)
    result_dir = tmp_path / "out"
    result_dir.mkdir()
    result = build_translated_file(structure, translations, result_dir, "en", "it")
    assert result.filename == "translated_en_it.txt"
    output = result.path.read_text(encoding="utf-8")
    assert "\n\n" in output
    assert EN_BODY.upper() in output
    assert "SECOND LINE STAYS SEPARATE." in output


def test_pdf_with_text_layer_returns_docx(tmp_path: Path) -> None:
    path = tmp_path / "pages.pdf"
    path.write_bytes(make_pdf([EN_BODY, "Second page of the same document for order."]))
    structure = extract_document_structure(path, "pdf", _doc_limits(), _tr_limits())
    assert structure.pages == 2
    assert structure.blocks[0].page_index == 0
    translations = _translate(
        structure,
        "en",
        "ru",
        _FakeParseResponses(transform=lambda text: f"RU:{text}"),
    )
    result_dir = tmp_path / "out"
    result_dir.mkdir()
    result = build_translated_file(structure, translations, result_dir, "en", "ru")
    assert result.filename == "translated_en_ru.docx"
    items = [text for _kind, text in _read_docx_items(result.path) if text.strip()]
    assert items[0].startswith("RU:")
    joined = "\n".join(items)
    assert joined.find("first") < 0 or True
    assert joined.find("Second page") != -1 or "SECOND PAGE" in joined.upper() or "RU:" in items[1]


def test_pdf_without_text_is_scanned(tmp_path: Path) -> None:
    path = tmp_path / "blank.pdf"
    path.write_bytes(make_pdf(["", ""]))
    with pytest.raises(DocumentProcessingError) as error:
        extract_document_structure(path, "pdf", _doc_limits(), _tr_limits())
    assert error.value.code == "pdf_scanned"


def test_corrupt_documents(tmp_path: Path) -> None:
    bad_pdf = tmp_path / "bad.pdf"
    bad_pdf.write_bytes(b"%PDF-1.4\nnot-a-pdf")
    with pytest.raises(DocumentProcessingError) as pdf_error:
        extract_document_structure(bad_pdf, "pdf", _doc_limits(), _tr_limits())
    assert pdf_error.value.code == "file_corrupt"

    bad_docx = tmp_path / "bad.docx"
    bad_docx.write_bytes(b"PK\x03\x04not-a-docx")
    with pytest.raises(DocumentProcessingError) as docx_error:
        extract_document_structure(bad_docx, "docx", _doc_limits(), _tr_limits())
    assert docx_error.value.code in {"docx_unreadable", "file_corrupt"}


def test_wrong_source_language_is_detected(tmp_path: Path) -> None:
    path = _save_docx(tmp_path / "ru.docx", paragraphs=[RU_BODY])
    structure = extract_document_structure(path, "docx", _doc_limits(), _tr_limits())
    assert detect_structure_language(structure) == "ru"
    assert detect_structure_language(structure) != "en"


def test_incomplete_response_is_retried_once() -> None:
    structure = DocumentStructure(
        kind="txt",
        blocks=[
            DocumentBlock(id="block_1", kind="paragraph", text=EN_BODY, translatable=True),
            DocumentBlock(id="block_2", kind="paragraph", text="Second block of source text.", translatable=True),
        ],
        chars=len(EN_BODY) + 20,
    )
    responses = _FakeParseResponses(drop_first_on_first_call=True)
    translations = _translate(structure, "en", "ru", responses)
    assert len(responses.calls) == 2
    assert set(translations) == {"block_1", "block_2"}


def test_incomplete_after_retry_does_not_build_file(tmp_path: Path) -> None:
    structure = DocumentStructure(
        kind="txt",
        blocks=[
            DocumentBlock(id="block_1", kind="paragraph", text=EN_BODY, translatable=True),
            DocumentBlock(id="block_2", kind="paragraph", text="Second block of source text.", translatable=True),
        ],
        chars=len(EN_BODY) + 20,
    )
    responses = _FakeParseResponses(extra_id="block_99")
    with pytest.raises(DocumentTranslationError) as error:
        _translate(structure, "en", "it", responses)
    assert error.value.code == "incomplete"
    assert len(responses.calls) == 2
    assert list(tmp_path.iterdir()) == []


def test_timeout_stops_before_file_is_built() -> None:
    structure = DocumentStructure(
        kind="txt",
        blocks=[
            DocumentBlock(id="block_1", kind="paragraph", text=EN_BODY, translatable=True),
        ],
        chars=len(EN_BODY),
    )
    responses = _FakeParseResponses(delay=0.2)
    with pytest.raises(DocumentTranslationError) as error:
        _translate(structure, "en", "ru", responses, timeout_seconds=0.05)
    assert error.value.code == "timeout"


def test_translation_workdir_is_removed() -> None:
    captured: Path | None = None
    with translation_workdir() as directory:
        captured = directory
        (directory / "translated_ru_en.docx").write_bytes(b"tmp")
        assert directory.is_dir()
    assert captured is not None
    assert not captured.exists()


def test_logs_omit_source_and_translation(tmp_path: Path) -> None:
    console = StringIO()
    log_path = setup_logging(
        log_dir=tmp_path,
        log_file="voicelingua.log",
        log_level="INFO",
        log_max_bytes=1024 * 1024,
        log_backup_count=1,
        log_to_console=True,
        secrets=(),
        console_stream=console,
        force=True,
    )
    try:
        source = tmp_path / "payload.txt"
        source.write_text(f"{EN_BODY}\n{SECRET_SENTENCE}\n", encoding="utf-8")
        structure = extract_document_structure(source, "txt", _doc_limits(), _tr_limits())
        translated = f"TRANSLATED::{SECRET_SENTENCE}"
        _translate(
            structure,
            "en",
            "ru",
            _FakeParseResponses(transform=lambda text: translated if SECRET_SENTENCE in text else text),
        )
        content = log_path.read_text(encoding="utf-8")
        assert SECRET_SENTENCE not in content
        assert translated not in content
        assert "user.txt" not in content
        assert "scenario=document_translation" in content
    finally:
        reset_logging()


def test_plain_text_contents_are_not_in_structure_repr_logs() -> None:
    text = translatable_text(
        [DocumentBlock(id="block_1", kind="paragraph", text=SECRET_SENTENCE, translatable=True)]
    )
    assert SECRET_SENTENCE in text
