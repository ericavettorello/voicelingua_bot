"""In-place DOCX translation tests. No live OpenAI or Telegram calls."""

from __future__ import annotations

import asyncio
import json
import zipfile
from io import StringIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_BREAK
from docx.oxml.ns import qn
from docx.oxml.parser import OxmlElement
from docx.shared import Inches, Pt, RGBColor

from app.config import DEFAULT_TEXT_MODEL
from app.logging_config import reset_logging, setup_logging
from app.services.document_translation_service import (
    DocumentTranslationError,
    translation_workdir,
)
from app.services.docx_translation_service import (
    DocxTextUnit,
    DocxTranslationLimits,
    TranslationBatchResult,
    TranslationUnitResult,
    _validate_unit_batch,
    apply_unit_translations,
    collect_body_units,
    compute_max_output_tokens,
    inspect_docx,
    pack_docx_batches,
    snapshot_docx,
    translate_docx_document,
    validate_translated_docx,
)
from tests.test_document_translation_service import EN_BODY, _tr_limits

HEADER_COMPANY = "ACME Letterhead Corporation"
HEADER_VAT = "VAT 1234567890"
FOOTER_ADDRESS = "10 Example Street, Berlin"
FOOTER_CONTACT = "https://acme.example / office@acme.example"
PNG_1x1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
)


def _completed_response(
    translations: list[TranslationUnitResult] | None,
    *,
    status: str = "completed",
    incomplete_reason: str | None = None,
    refusal: bool = False,
) -> SimpleNamespace:
    output = [SimpleNamespace(type="refusal", refusal="blocked")] if refusal else []
    details = SimpleNamespace(reason=incomplete_reason) if incomplete_reason else None
    parsed = None
    if translations is not None:
        parsed = TranslationBatchResult(translations=translations)
    return SimpleNamespace(
        status=status,
        incomplete_details=details,
        output_parsed=parsed,
        output=output,
        usage=SimpleNamespace(
            input_tokens=12,
            output_tokens=40,
            total_tokens=52,
            output_tokens_details=SimpleNamespace(reasoning_tokens=4),
        ),
    )


class _FakeDocxParse:
    def __init__(
        self,
        *,
        transform=None,
        drop_first_unit_once: bool = False,
        extra_id: bool = False,
        duplicate_first: bool = False,
        always_drop_last: bool = False,
        incomplete_once: bool = False,
        status: str = "completed",
        incomplete_reason: str | None = None,
        refusal: bool = False,
        parsed_missing: bool = False,
    ) -> None:
        self.calls: list[dict[str, object]] = []
        self.transform = transform or (lambda text: f"TR:{text}")
        self.drop_first_unit_once = drop_first_unit_once
        self.extra_id = extra_id
        self.duplicate_first = duplicate_first
        self.always_drop_last = always_drop_last
        self.incomplete_once = incomplete_once
        self.status = status
        self.incomplete_reason = incomplete_reason
        self.refusal = refusal
        self.parsed_missing = parsed_missing

    async def parse(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        payload = json.loads(str(kwargs["input"]))
        if self.refusal:
            return _completed_response([], refusal=True)
        if self.parsed_missing:
            return _completed_response(None, status="completed")
        if self.incomplete_once and len(self.calls) == 1:
            partial = [
                TranslationUnitResult(
                    id=str(payload[0]["id"]),
                    translated_text="PARTIAL",
                )
            ]
            return _completed_response(
                partial,
                status="incomplete",
                incomplete_reason="max_output_tokens",
            )
        if self.status == "incomplete":
            partial = [
                TranslationUnitResult(
                    id=str(item["id"]),
                    translated_text="PARTIAL",
                )
                for item in payload[:1]
            ]
            return _completed_response(
                partial,
                status="incomplete",
                incomplete_reason=self.incomplete_reason or "max_output_tokens",
            )
        items: list[TranslationUnitResult] = []
        skip_first = self.drop_first_unit_once and len(self.calls) == 1
        for index, item in enumerate(payload):
            if skip_first and index == 0:
                continue
            if self.always_drop_last and index == len(payload) - 1:
                continue
            items.append(
                TranslationUnitResult(
                    id=str(item["id"]),
                    translated_text=self.transform(str(item["text"])),
                )
            )
        if self.extra_id:
            items.append(TranslationUnitResult(id="docx_extra", translated_text="x"))
        if self.duplicate_first and items:
            items.append(TranslationUnitResult(id=items[0].id, translated_text="dup"))
        return _completed_response(items)


class _FakeClient:
    def __init__(self, responses: _FakeDocxParse) -> None:
        self.responses = responses


def _set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    shading.set(qn("w:val"), "clear")
    tc_pr.append(shading)


def _add_hyperlink(paragraph, url: str, text: str) -> None:
    part = paragraph.part
    rel = part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), rel)
    run = OxmlElement("w:r")
    text_el = OxmlElement("w:t")
    text_el.text = text
    run.append(text_el)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def _story_text(container) -> str:
    parts: list[str] = []
    for paragraph in container.paragraphs:
        parts.append(paragraph.text)
    for table in container.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def _write_png(path: Path) -> Path:
    path.write_bytes(PNG_1x1)
    return path


def _build_complex_docx(path: Path, png_path: Path) -> Path:
    document = Document()
    section = document.sections[0]
    section.left_margin = Inches(1.25)
    section.different_first_page_header_footer = True
    document.settings.odd_and_even_pages_header_footer = True

    header = section.header
    header.is_linked_to_previous = False
    header_run = header.paragraphs[0].add_run()
    header_run.add_picture(str(png_path), width=Inches(0.4))
    header.paragraphs[0].add_run(f" {HEADER_COMPANY}")
    header_table = header.add_table(1, 2, Inches(5))
    header_table.cell(0, 0).text = HEADER_VAT
    header_table.cell(0, 1).text = "Bank details remain here"

    first_header = section.first_page_header
    first_header.is_linked_to_previous = False
    first_header.paragraphs[0].text = f"First page: {HEADER_COMPANY}"

    even_header = section.even_page_header
    even_header.is_linked_to_previous = False
    even_header.paragraphs[0].text = f"Even page: {HEADER_COMPANY}"

    footer = section.footer
    footer.is_linked_to_previous = False
    footer.paragraphs[0].text = FOOTER_ADDRESS
    footer.paragraphs[0].runs[0].font.size = Pt(8)
    footer.add_paragraph(FOOTER_CONTACT)

    first_footer = section.first_page_footer
    first_footer.is_linked_to_previous = False
    first_footer.paragraphs[0].text = f"First footer {FOOTER_ADDRESS}"

    even_footer = section.even_page_footer
    even_footer.is_linked_to_previous = False
    even_footer.paragraphs[0].text = f"Even footer {FOOTER_ADDRESS}"

    document.add_heading("Body heading one", level=1)
    document.add_paragraph(EN_BODY)
    empty = document.add_paragraph("")
    empty.add_run("")
    mixed = document.add_paragraph()
    bold = mixed.add_run("Bold source ")
    bold.bold = True
    italic = mixed.add_run("italic source")
    italic.italic = True
    italic.font.color.rgb = RGBColor(0x11, 0x22, 0x33)
    document.add_paragraph("Bullet item one", style="List Bullet")
    document.add_paragraph("Bullet item two", style="List Bullet")
    document.add_paragraph("Numbered item one", style="List Number")
    document.add_paragraph("Numbered item two", style="List Number")

    table = document.add_table(rows=3, cols=3)
    try:
        table.style = "Table Grid"
    except (KeyError, ValueError):
        pass
    values = [
        ["A1 cell", "A2 cell", "A3 cell"],
        ["B1 first paragraph", "", "B3 cell"],
        ["C1 cell", "C2 cell", "C3 cell"],
    ]
    for row_index, row in enumerate(values):
        for col_index, value in enumerate(row):
            table.cell(row_index, col_index).text = value
    _set_cell_shading(table.cell(0, 2), "D9E2F3")
    table.cell(1, 0).add_paragraph("B1 second paragraph")
    table.cell(0, 0).merge(table.cell(0, 1))
    nested_host = table.cell(2, 2)
    nested = nested_host.add_table(rows=1, cols=2)
    nested.cell(0, 0).text = "Nested left"
    nested.cell(0, 1).text = "Nested right"

    picture_paragraph = document.add_paragraph()
    picture_paragraph.add_run().add_picture(str(png_path), width=Inches(0.5))
    picture_paragraph.add_run(" Caption after image")

    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    document.add_heading("Second page heading", level=2)

    link_paragraph = document.add_paragraph()
    _add_hyperlink(link_paragraph, "https://example.test/path", "Visible link text")

    landscape = document.add_section()
    landscape.orientation = WD_ORIENT.LANDSCAPE
    landscape.page_width, landscape.page_height = landscape.page_height, landscape.page_width
    landscape.header.is_linked_to_previous = True
    landscape.footer.is_linked_to_previous = True
    document.add_paragraph("Landscape section body paragraph for translation.")

    document.save(str(path))
    return path


def _docx_limits(**overrides: object) -> DocxTranslationLimits:
    values: dict[str, object] = {
        "max_chars": 50000,
        "max_chunks": 20,
        "timeout_seconds": 300.0,
        "min_text_chars": 40,
        "batch_max_units": 8,
        "batch_max_chars": 4000,
        "max_output_tokens": 6000,
        "max_retries": 2,
        "single_retry": True,
        "reasoning_effort": "low",
    }
    values.update(overrides)
    return DocxTranslationLimits(**values)  # type: ignore[arg-type]


def _payload_ids(call: dict[str, object]) -> list[str]:
    return [str(item["id"]) for item in json.loads(str(call["input"]))]


def _texts_totaling(total_chars: int, count: int) -> list[str]:
    parts: list[str] = []
    remaining = total_chars
    for index in range(count):
        left = count - index
        size = remaining if index == count - 1 else max(1, remaining // left)
        token = f"U{index:02d}"
        if size <= len(token):
            part = token[:size]
        else:
            part = token + ("x" * (size - len(token)))
        parts.append(part)
        remaining -= len(part)
    return parts


def _translate_docx(
    path: Path,
    tmp_path: Path,
    responses: _FakeDocxParse,
    source="en",
    target="ru",
    limits=None,
):
    client = _FakeClient(responses)
    out = tmp_path / "out"
    out.mkdir(parents=True, exist_ok=True)
    return asyncio.run(
        translate_docx_document(
            path,
            out,
            source,
            target,
            client=client,  # type: ignore[arg-type]
            model=DEFAULT_TEXT_MODEL,
            limits=limits or _tr_limits(),
        )
    )


def test_table_remains_table_with_same_grid(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    before = snapshot_docx(source)
    responses = _FakeDocxParse()
    result, _fallbacks = _translate_docx(source, tmp_path, responses)
    opened = Document(str(result.path))
    assert len(opened.tables) == before.top_level_tables
    assert len(opened.tables[0].rows) == 3
    assert len(opened.tables[0].columns) == 3
    after = snapshot_docx(result.path, opened)
    assert after.merged_cells >= before.merged_cells
    assert after.nested_tables >= 1
    assert after.unique_cells == before.unique_cells


def test_cell_text_translated_and_empty_cell_kept(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    result, _fallbacks = _translate_docx(source, tmp_path, _FakeDocxParse())
    table = Document(str(result.path)).tables[0]
    assert table.cell(0, 0).text.startswith("TR:")
    assert "B1 second paragraph" in table.cell(1, 0).text or "TR:B1" in table.cell(1, 0).text
    assert table.cell(1, 1).text.strip() == ""
    nested = table.cell(2, 2).tables[0]
    assert nested.cell(0, 0).text.startswith("TR:")


def test_headings_lists_and_runs_preserved(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    result, _fallbacks = _translate_docx(source, tmp_path, _FakeDocxParse())
    document = Document(str(result.path))
    styles = [str(getattr(paragraph.style, "name", "")) for paragraph in document.paragraphs]
    assert any(name.startswith("Heading") for name in styles)
    assert "List Bullet" in styles
    assert "List Number" in styles
    bold_found = False
    italic_found = False
    for paragraph in document.paragraphs:
        for run in paragraph.runs:
            if run.bold:
                bold_found = True
            if run.italic:
                italic_found = True
    assert bold_found
    assert italic_found


def test_images_media_and_page_setup_preserved(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    before = snapshot_docx(source)
    result, _fallbacks = _translate_docx(source, tmp_path, _FakeDocxParse())
    after = snapshot_docx(result.path)
    assert before.media_names
    assert before.media_names.issubset(after.media_names)
    assert after.sections == before.sections
    assert after.orientations == before.orientations
    assert after.page_sizes == before.page_sizes
    Document(str(result.path))


def test_headers_and_footers_are_not_translated(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    original = Document(str(source))
    orig_header = _story_text(original.sections[0].header)
    orig_footer = _story_text(original.sections[0].footer)
    orig_first = original.sections[0].first_page_header.paragraphs[0].text
    orig_even = original.sections[0].even_page_header.paragraphs[0].text
    responses = _FakeDocxParse()
    result, _fallbacks = _translate_docx(source, tmp_path, responses)
    translated = Document(str(result.path))
    assert _story_text(translated.sections[0].header) == orig_header
    assert _story_text(translated.sections[0].footer) == orig_footer
    assert translated.sections[0].first_page_header.paragraphs[0].text == orig_first
    assert translated.sections[0].even_page_header.paragraphs[0].text == orig_even
    assert HEADER_COMPANY in _story_text(translated.sections[0].header)
    assert FOOTER_ADDRESS in _story_text(translated.sections[0].footer)
    assert translated.sections[0].header.tables
    payload = " ".join(str(call["input"]) for call in responses.calls)
    assert HEADER_COMPANY not in payload
    assert HEADER_VAT not in payload
    assert FOOTER_ADDRESS not in payload
    assert FOOTER_CONTACT not in payload
    body = "\n".join(p.text for p in translated.paragraphs)
    assert "TR:" in body


def test_hyperlink_keeps_url(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    result, _fallbacks = _translate_docx(source, tmp_path, _FakeDocxParse())
    document = Document(str(result.path))
    found = False
    for paragraph in document.paragraphs:
        for item in paragraph.iter_inner_content():
            address = getattr(item, "address", None)
            if address == "https://example.test/path":
                found = True
    assert found is True


def test_merged_cell_not_translated_twice(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    document = Document(str(source))
    units = collect_body_units(document)
    merged_units = [
        unit
        for unit in units
        if unit.unit_type == "table_cell_paragraph" and "A1 cell" in unit.source_text
    ]
    assert len(merged_units) == 1


def test_missing_ids_retry_only_those_units(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    retry = _FakeDocxParse(drop_first_unit_once=True)
    result, _fallbacks = _translate_docx(source, tmp_path, retry)
    assert retry.calls
    first_ids = _payload_ids(retry.calls[0])
    dropped = first_ids[0]
    later_ids: list[str] = []
    for call in retry.calls[1:]:
        later_ids.extend(_payload_ids(call))
    kept = set(first_ids) - {dropped}
    assert dropped in later_ids
    assert kept.isdisjoint(set(later_ids))
    opened = Document(str(result.path))
    assert any(paragraph.text.startswith("TR:") for paragraph in opened.paragraphs)


def test_incomplete_after_two_attempts_does_not_send_file(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    failing = _FakeDocxParse(always_drop_last=True)
    with pytest.raises(DocumentTranslationError) as error:
        _translate_docx(source, tmp_path / "fail", failing, limits=_docx_limits(max_retries=2))
    assert error.value.code == "missing_unit_ids"
    assert 1 <= len(failing.calls) <= 4
    leftover = list((tmp_path / "fail").rglob("*.docx")) if (tmp_path / "fail").exists() else []
    assert leftover == []


def test_result_reopens_and_temp_files_are_removed(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    captured: Path | None = None
    with translation_workdir() as directory:
        captured = directory
        result, _fallbacks = asyncio.run(
            translate_docx_document(
                source,
                directory,
                "en",
                "ru",
                client=_FakeClient(_FakeDocxParse()),  # type: ignore[arg-type]
                model=DEFAULT_TEXT_MODEL,
                limits=_tr_limits(),
            )
        )
        Document(str(result.path))
        validate_translated_docx(result.path, snapshot_docx(source))
        assert result.filename == "translated_en_ru.docx"
        assert result.path.exists()
    assert captured is not None
    assert not captured.exists()


def test_logs_omit_letterhead_and_body_text(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    console = StringIO()
    log_path = setup_logging(
        log_dir=tmp_path / "logs",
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
        _translate_docx(source, tmp_path, _FakeDocxParse())
        content = log_path.read_text(encoding="utf-8")
        assert HEADER_COMPANY not in content
        assert FOOTER_ADDRESS not in content
        assert EN_BODY not in content
        assert "TR:" not in content
        assert "company_header_preserved=true" in content
        assert "company_footer_preserved=true" in content
        assert "expected_units_count=" in content
        assert "max_output_tokens=" in content
        assert HEADER_COMPANY not in console.getvalue()
    finally:
        reset_logging()


def test_paragraph_order_and_empty_paragraphs_kept(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    before = Document(str(source))
    before_flags = [(str(getattr(p.style, "name", "")), bool((p.text or "").strip())) for p in before.paragraphs]
    result, _fallbacks = _translate_docx(source, tmp_path, _FakeDocxParse())
    after = Document(str(result.path))
    after_flags = [(str(getattr(p.style, "name", "")), bool((p.text or "").strip())) for p in after.paragraphs]
    assert before_flags == after_flags
    assert any(not filled for _style, filled in after_flags)


def test_letterhead_excluded_from_body_units_and_openai(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    inspection = inspect_docx(source)
    assert HEADER_COMPANY not in inspection.body_text
    assert HEADER_VAT not in inspection.body_text
    assert FOOTER_ADDRESS not in inspection.body_text
    assert inspection.has_header is True
    assert inspection.has_footer is True
    assert inspection.has_first_header_footer is True
    units = collect_body_units(Document(str(source)))
    joined = "\n".join(unit.source_text for unit in units)
    assert HEADER_COMPANY not in joined
    responses = _FakeDocxParse()
    result, _fallbacks = _translate_docx(source, tmp_path, responses)
    assert all(call.get("store") is False for call in responses.calls)
    assert all(call.get("reasoning") == {"effort": "low"} for call in responses.calls)
    assert all(call.get("text_format") is TranslationBatchResult for call in responses.calls)
    payload = " ".join(str(call["input"]) for call in responses.calls)
    assert "office@acme.example" not in payload
    document = Document(str(result.path))
    assert document.sections[1].header.is_linked_to_previous is True
    assert document.sections[1].footer.is_linked_to_previous is True
    original = Document(str(source))
    assert (
        document.sections[0].first_page_footer.paragraphs[0].text
        == original.sections[0].first_page_footer.paragraphs[0].text
    )
    assert (
        document.sections[0].even_page_footer.paragraphs[0].text
        == original.sections[0].even_page_footer.paragraphs[0].text
    )


def test_cell_shading_and_header_media_preserved(tmp_path: Path) -> None:
    png = _write_png(tmp_path / "logo.png")
    source = _build_complex_docx(tmp_path / "source.docx", png)
    before_names = snapshot_docx(source).media_names
    result, _fallbacks = _translate_docx(source, tmp_path, _FakeDocxParse())
    table = Document(str(result.path)).tables[0]
    xml = table.cell(0, 2)._tc.xml
    assert "D9E2F3" in xml
    assert int(table.cell(0, 0)._tc.grid_span or 1) >= 2
    with zipfile.ZipFile(result.path) as archive:
        names = archive.namelist()
    assert any(name.startswith("word/media/") for name in names)
    assert any("header" in name for name in names)
    assert before_names.issubset(snapshot_docx(result.path).media_names)


def test_run_fallback_keeps_paragraph_and_formatting(tmp_path: Path) -> None:
    document = Document()
    paragraph = document.add_paragraph()
    bold = paragraph.add_run("Hello ")
    bold.bold = True
    italic = paragraph.add_run("world")
    italic.italic = True
    units = collect_body_units(document)
    target = next(unit for unit in units if unit.translatable)
    fallbacks = apply_unit_translations(units, {target.unit_id: "Translated whole paragraph"})
    assert fallbacks == 1
    assert "Translated whole paragraph" in paragraph.text
    assert paragraph.runs[0].bold is True
    assert paragraph.runs[1].italic is True
    path = tmp_path / "fallback.docx"
    document.save(str(path))
    Document(str(path))


def _set_body_paragraphs(document: Document, texts: list[str]) -> None:
    remaining = list(texts)
    if document.paragraphs and remaining:
        document.paragraphs[0].text = remaining.pop(0)
    for text in remaining:
        document.add_paragraph(text)


def _build_journal_style_39(path: Path) -> Path:
    document = Document()
    parts = _texts_totaling(645, 39)
    _set_body_paragraphs(document, parts[:5] + ["", ""])
    tables = [
        document.add_table(rows=6, cols=6),
        document.add_table(rows=5, cols=4),
        document.add_table(rows=3, cols=2),
    ]
    index = 5
    for table in tables:
        seen: set[object] = set()
        for row in table.rows:
            for cell in row.cells:
                key = cell._tc
                if key in seen:
                    continue
                seen.add(key)
                if index < 39:
                    cell.text = parts[index]
                    index += 1
    document.save(str(path))
    return path


def _build_journal_style_36(path: Path) -> Path:
    document = Document()
    parts = _texts_totaling(1409, 36)
    _set_body_paragraphs(document, parts + [""] * 6)
    document.save(str(path))
    return path


def test_journal_style_39_units_are_split_into_several_batches(tmp_path: Path) -> None:
    source = _build_journal_style_39(tmp_path / "journal39.docx")
    inspection = inspect_docx(source)
    assert inspection.paragraph_count == 69
    assert inspection.table_count == 3
    assert inspection.cell_count == 62
    assert inspection.unit_count == 39
    assert inspection.translatable_chars == 683
    units = [unit for unit in collect_body_units(Document(str(source))) if unit.translatable]
    batches = pack_docx_batches(units, max_units=8, max_chars=4000)
    assert len(batches) >= 5
    assert all(len(batch) <= 8 for batch in batches)
    assert [unit.unit_id for batch in batches for unit in batch] == [unit.unit_id for unit in units]
    responses = _FakeDocxParse()
    result, _fallbacks = _translate_docx(source, tmp_path, responses)
    assert len(responses.calls) >= 5
    assert max(len(_payload_ids(call)) for call in responses.calls) <= 8
    translated = Document(str(result.path))
    assert len(translated.tables) == 3
    assert len(translated.tables[0].rows) == 6
    sent_ids = [unit_id for call in responses.calls for unit_id in _payload_ids(call)]
    assert set(sent_ids) == {unit.unit_id for unit in units}


def test_journal_style_36_units_are_fully_translated(tmp_path: Path) -> None:
    source = _build_journal_style_36(tmp_path / "journal36.docx")
    inspection = inspect_docx(source)
    assert inspection.paragraph_count == 42
    assert inspection.table_count == 0
    assert inspection.unit_count == 36
    assert inspection.translatable_chars == 1444
    responses = _FakeDocxParse()
    result, _fallbacks = _translate_docx(source, tmp_path, responses)
    assert len(responses.calls) >= 5
    assert max(len(_payload_ids(call)) for call in responses.calls) <= 8
    body = "\n".join(paragraph.text for paragraph in Document(str(result.path)).paragraphs)
    assert body.count("TR:") == 36


def test_max_output_tokens_shrinks_batch_and_ignores_partial(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    source = _build_journal_style_36(tmp_path / "incomplete.docx")
    responses = _FakeDocxParse(incomplete_once=True)
    with caplog.at_level("INFO"):
        result, _fallbacks = _translate_docx(source, tmp_path, responses, limits=_docx_limits())
    sizes = [len(_payload_ids(call)) for call in responses.calls]
    assert sizes[0] > 1
    assert any(size < sizes[0] for size in sizes[1:])
    first_ids = tuple(_payload_ids(responses.calls[0]))
    first_tokens = responses.calls[0]["max_output_tokens"]
    for call in responses.calls[1:]:
        same_ids = tuple(_payload_ids(call)) == first_ids
        same_tokens = call["max_output_tokens"] == first_tokens
        assert not (same_ids and same_tokens)
    body = "\n".join(paragraph.text for paragraph in Document(str(result.path)).paragraphs)
    assert "PARTIAL" not in body
    assert "error_type=max_output_tokens" in caplog.text
    assert "incomplete_reason=max_output_tokens" in caplog.text
    assert "status=incomplete" in caplog.text


def test_duplicate_and_unexpected_ids_are_validated() -> None:
    units = [
        DocxTextUnit(
            unit_id="docx_0001",
            unit_type="body_paragraph",
            source_text="One",
            translatable=True,
            paragraph=None,
        ),
        DocxTextUnit(
            unit_id="docx_0002",
            unit_type="body_paragraph",
            source_text="Two",
            translatable=True,
            paragraph=None,
        ),
    ]
    parsed = [
        TranslationUnitResult(id="docx_0001", translated_text="A"),
        TranslationUnitResult(id="docx_0001", translated_text="B"),
        TranslationUnitResult(id="docx_9999", translated_text="C"),
    ]
    outcome = _validate_unit_batch(units, parsed)
    assert outcome.duplicate_units_count == 1
    assert outcome.unexpected_units_count == 1
    assert outcome.missing_units_count == 1
    assert outcome.code == "duplicate_unit_ids"
    assert "docx_0002" in outcome.missing_ids


def test_duplicate_unexpected_ids_do_not_block_complete_batch(tmp_path: Path) -> None:
    source = _build_journal_style_36(tmp_path / "dup.docx")
    responses = _FakeDocxParse(extra_id=True, duplicate_first=True)
    result, _fallbacks = _translate_docx(source, tmp_path, responses)
    assert Document(str(result.path)).paragraphs[0].text.startswith("TR:")


def test_refusal_is_not_treated_as_translation(tmp_path: Path) -> None:
    source = _build_journal_style_36(tmp_path / "refusal.docx")
    with pytest.raises(DocumentTranslationError) as error:
        _translate_docx(source, tmp_path, _FakeDocxParse(refusal=True))
    assert error.value.code == "refusal"


def test_timeout_is_mapped_without_partial_file(tmp_path: Path) -> None:
    source = _build_journal_style_36(tmp_path / "timeout.docx")

    class _SlowParse(_FakeDocxParse):
        async def parse(self, **kwargs: object) -> object:
            await asyncio.sleep(0.05)
            return await super().parse(**kwargs)

    responses = _SlowParse()
    with pytest.raises(DocumentTranslationError) as error:
        _translate_docx(
            source,
            tmp_path / "timeout_out",
            responses,
            limits=_docx_limits(timeout_seconds=0.001),
        )
    assert error.value.code == "timeout"
    leftover = list((tmp_path / "timeout_out").rglob("*.docx"))
    assert leftover == []


def test_max_output_tokens_is_not_source_char_count() -> None:
    tokens = compute_max_output_tokens(units=39, chars=683, configured=6000)
    assert tokens != 683
    assert tokens >= 1500
    assert tokens <= 6000


def test_technical_blank_units_are_not_sent(tmp_path: Path) -> None:
    document = Document()
    _set_body_paragraphs(
        document,
        [
            "Visible heading for a technical document body.",
            "",
            "   ",
            "\n",
        ],
    )
    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    document.add_paragraph("Caption text")
    path = tmp_path / "technical.docx"
    document.save(str(path))
    units = collect_body_units(Document(str(path)))
    translatable = [unit for unit in units if unit.translatable]
    assert {unit.source_text for unit in translatable} == {
        "Visible heading for a technical document body.",
        "Caption text",
    }
    responses = _FakeDocxParse()
    _translate_docx(path, tmp_path, responses, limits=_docx_limits(min_text_chars=10))
    sent_texts = [
        str(item["text"])
        for call in responses.calls
        for item in json.loads(str(call["input"]))
    ]
    assert "Visible heading for a technical document body." in sent_texts
    assert "Caption text" in sent_texts
    assert all(item.strip() for item in sent_texts)
