"""Local extraction of text from PDF, DOCX, and TXT uploads."""

from __future__ import annotations

import io
import logging
import re
import tempfile
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from pypdf import PdfReader
from pypdf.errors import FileNotDecryptedError, PdfReadError

logger = logging.getLogger(__name__)

PDF_MAGIC = b"%PDF"
ZIP_MAGIC = b"PK"
ALLOWED_EXTENSIONS = frozenset({".pdf", ".docx", ".txt"})
ALLOWED_MIME_BY_KIND = {
    "pdf": frozenset(
        {
            "application/pdf",
            "application/x-pdf",
            "application/octet-stream",
        }
    ),
    "docx": frozenset(
        {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/zip",
            "application/octet-stream",
        }
    ),
    "txt": frozenset(
        {
            "text/plain",
            "text/txt",
            "application/octet-stream",
        }
    ),
}
KIND_TO_EXTENSION = {"pdf": ".pdf", "docx": ".docx", "txt": ".txt"}

_MULTI_BLANK = re.compile(r"\n{3,}")
_MULTI_SPACE = re.compile(r"[^\S\n]+")
_CYRILLIC = re.compile(r"[А-Яа-яЁёІіЇїЄє]")
_LATIN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")
_WORD = re.compile(r"[A-Za-zÀ-ÿ']+|[\u0400-\u04FFЁё]+", re.UNICODE)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…;:])\s+")

_EN_WORDS = frozenset(
    {
        "the",
        "and",
        "of",
        "to",
        "in",
        "is",
        "that",
        "for",
        "with",
        "this",
        "from",
        "are",
        "was",
        "have",
        "not",
        "be",
        "by",
        "or",
        "as",
        "at",
        "an",
        "it",
        "on",
        "which",
        "their",
    }
)
_IT_WORDS = frozenset(
    {
        "il",
        "lo",
        "la",
        "gli",
        "le",
        "che",
        "per",
        "con",
        "una",
        "un",
        "del",
        "della",
        "dei",
        "delle",
        "sono",
        "questo",
        "questa",
        "anche",
        "non",
        "di",
        "da",
        "nel",
        "nella",
        "degli",
        "più",
        "come",
        "hanno",
    }
)
_RU_WORDS = frozenset(
    {
        "что",
        "это",
        "как",
        "для",
        "или",
        "при",
        "его",
        "она",
        "они",
        "был",
        "была",
        "будет",
        "этот",
        "этой",
        "также",
        "только",
        "может",
        "если",
        "все",
        "уже",
        "после",
        "чтобы",
        "когда",
        "между",
    }
)


class DocumentProcessingError(Exception):
    """Raised when a document cannot be validated or read."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class DocumentLimits:
    """Size and extraction limits loaded from configuration."""

    max_size_bytes: int
    max_pages: int
    max_chars: int
    min_text_chars: int
    chunk_chars: int
    max_chunks: int


@dataclass(frozen=True)
class ExtractedDocument:
    """Normalized text extracted from an uploaded file."""

    text: str
    kind: str
    pages: int | None
    chars: int


def max_document_size_bytes(max_size_mb: int) -> int:
    """Convert the configured megabyte limit to bytes."""
    return max_size_mb * 1024 * 1024


def exceeds_document_size(file_size: int | None, max_size_mb: int) -> bool:
    """Return True if Telegram file_size is present and above the limit."""
    if file_size is None:
        return False
    return file_size > max_document_size_bytes(max_size_mb)


def normalize_extension(filename: str | None) -> str:
    """Return a lowercase extension, or an empty string if it is missing."""
    if not filename:
        return ""
    return Path(filename).suffix.lower()


@contextmanager
def document_workdir() -> Iterator[Path]:
    """Create a unique temporary directory and delete it afterwards."""
    with tempfile.TemporaryDirectory(
        prefix="voicelingua_doc_",
        ignore_cleanup_errors=True,
    ) as directory:
        yield Path(directory)
    logger.debug("temp_workdir_removed kind=document")


def unique_document_path(directory: Path, extension: str) -> Path:
    """Build a unique path inside directory using only a trusted extension."""
    safe_extension = extension.lower()
    if safe_extension not in ALLOWED_EXTENSIONS:
        raise DocumentProcessingError("unsupported_format")
    return directory / f"{uuid4().hex}{safe_extension}"


def detect_kind_from_bytes(content: bytes) -> str | None:
    """Detect pdf/docx from magic bytes. TXT is not inferred from binary."""
    if content.startswith(PDF_MAGIC):
        return "pdf"
    if content.startswith(ZIP_MAGIC) or zipfile.is_zipfile(io.BytesIO(content)):
        if _is_docx_zip(content):
            return "docx"
        return None
    return None


def _is_docx_zip(content: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
            uncompressed = sum(info.file_size for info in archive.infolist())
            if uncompressed > 200 * 1024 * 1024:
                raise DocumentProcessingError("file_corrupt")
            return "[Content_Types].xml" in names and any(
                name.startswith("word/") for name in names
            )
    except DocumentProcessingError:
        raise
    except zipfile.BadZipFile:
        return False


def _normalize_mime(mime_type: str | None) -> str:
    if not mime_type:
        return ""
    return mime_type.split(";", 1)[0].strip().lower()


def _claimed_kind(filename: str | None) -> str | None:
    extension = normalize_extension(filename)
    mapping = {".pdf": "pdf", ".docx": "docx", ".txt": "txt"}
    return mapping.get(extension)


def is_legacy_word_doc(filename: str | None, mime_type: str | None = None) -> bool:
    """True for old binary Word .doc files that this bot does not translate."""
    extension = normalize_extension(filename)
    mime = _normalize_mime(mime_type)
    if extension == ".doc":
        return True
    return mime in {"application/msword", "application/x-msword"}


def validate_document(
    *,
    filename: str | None,
    mime_type: str | None,
    file_size: int | None,
    content: bytes,
    limits: DocumentLimits,
) -> str:
    """Validate size, extension, MIME, and file signature. Return the document kind."""
    if file_size is not None and file_size > limits.max_size_bytes:
        raise DocumentProcessingError("file_too_large")
    if len(content) > limits.max_size_bytes:
        raise DocumentProcessingError("file_too_large")
    if not content:
        raise DocumentProcessingError("file_corrupt")

    claimed = _claimed_kind(filename)
    detected = detect_kind_from_bytes(content)
    mime = _normalize_mime(mime_type)

    if claimed is None and detected is None:
        raise DocumentProcessingError("unsupported_format")
    if claimed is None:
        kind = detected
    elif detected is None:
        if claimed != "txt":
            raise DocumentProcessingError("content_mismatch")
        if b"\x00" in content[:4096]:
            raise DocumentProcessingError("content_mismatch")
        kind = "txt"
    elif claimed != detected:
        raise DocumentProcessingError("content_mismatch")
    else:
        kind = claimed

    if kind not in KIND_TO_EXTENSION:
        raise DocumentProcessingError("unsupported_format")
    if mime and mime not in ALLOWED_MIME_BY_KIND[kind]:
        if mime.startswith(("image/", "video/", "audio/")):
            raise DocumentProcessingError("unsupported_format")
        raise DocumentProcessingError("content_mismatch")
    return kind


def normalize_extracted_text(text: str) -> str:
    """Collapse extra spaces and blank lines while keeping paragraphs."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    lines = [_MULTI_SPACE.sub(" ", line).strip() for line in cleaned.split("\n")]
    joined = "\n".join(lines)
    return _MULTI_BLANK.sub("\n\n", joined).strip()


def split_document_text(
    text: str,
    chunk_chars: int,
    min_chunk_chars: int = 40,
) -> list[str]:
    """Split text into chunks on paragraph boundaries when possible."""
    if chunk_chars < 1:
        raise DocumentProcessingError("document_too_long")
    normalized = text.strip()
    if not normalized:
        return []
    if len(normalized) <= chunk_chars:
        return [normalized]

    chunks: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current.strip():
            chunks.append(current.strip())
        current = ""

    for paragraph in re.split(r"\n{2,}", normalized):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        candidate = paragraph if not current else f"{current}\n\n{paragraph}"
        if len(candidate) <= chunk_chars:
            current = candidate
            continue
        flush()
        if len(paragraph) <= chunk_chars:
            current = paragraph
            continue
        for piece in _split_oversized(paragraph, chunk_chars):
            if current and len(current) + 2 + len(piece) <= chunk_chars:
                current = f"{current}\n\n{piece}"
            else:
                flush()
                current = piece
    flush()

    if (
        len(chunks) >= 2
        and len(chunks[-1]) < min_chunk_chars
        and len(chunks[-2]) + 2 + len(chunks[-1]) <= chunk_chars
    ):
        chunks[-2] = f"{chunks[-2]}\n\n{chunks[-1]}"
        chunks.pop()
    return chunks


def _split_oversized(text: str, limit: int) -> list[str]:
    if len(text) <= limit:
        return [text]
    sentences = [item.strip() for item in _SENTENCE_SPLIT.split(text) if item.strip()]
    if len(sentences) <= 1:
        return _split_by_chars(text, limit)

    packed: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > limit:
            if current:
                packed.append(current)
                current = ""
            packed.extend(_split_by_chars(sentence, limit))
            continue
        candidate = sentence if not current else f"{current} {sentence}"
        if len(candidate) <= limit:
            current = candidate
        else:
            packed.append(current)
            current = sentence
    if current:
        packed.append(current)
    return packed


def _split_by_chars(text: str, limit: int) -> list[str]:
    parts: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + limit, length)
        if end < length:
            window = text[start:end]
            space = window.rfind(" ")
            if space >= limit // 2:
                end = start + space + 1
        piece = text[start:end].strip()
        if piece:
            parts.append(piece)
        start = end
    return parts


def detect_document_language(text: str) -> str | None:
    """Return ru/en/it when the document language is confident, otherwise None."""
    sample = text[:8000]
    cyrillic = len(_CYRILLIC.findall(sample))
    latin = len(_LATIN.findall(sample))
    letters = cyrillic + latin
    if letters < 20:
        return None

    words = [match.group(0).casefold() for match in _WORD.finditer(sample)]
    ru_score = sum(1 for word in words if word in _RU_WORDS)
    en_score = sum(1 for word in words if word in _EN_WORDS)
    it_score = sum(1 for word in words if word in _IT_WORDS)

    if cyrillic / letters >= 0.35:
        return "ru"
    if ru_score >= 3 and ru_score >= max(en_score, it_score) * 1.5:
        return "ru"
    if en_score >= 3 and en_score >= it_score * 1.5 and cyrillic / letters < 0.2:
        return "en"
    if it_score >= 3 and it_score >= en_score * 1.5 and cyrillic / letters < 0.2:
        return "it"
    return None


def extract_pdf_pages(path: Path, limits: DocumentLimits) -> tuple[list[str], int]:
    """Extract text from every PDF page, preserving page order."""
    try:
        reader = PdfReader(str(path))
    except PdfReadError as exc:
        logger.warning(
            "scenario=document action=pdf_open_error error_type=%s",
            type(exc).__name__,
        )
        raise DocumentProcessingError("file_corrupt") from exc
    except Exception as err:
        logger.warning(
            "scenario=document action=pdf_open_error error_type=%s",
            type(err).__name__,
        )
        raise DocumentProcessingError("file_corrupt") from err

    if getattr(reader, "is_encrypted", False):
        try:
            result = reader.decrypt("")
            if int(result) == 0:
                raise DocumentProcessingError("pdf_encrypted")
        except DocumentProcessingError:
            raise
        except (FileNotDecryptedError, PdfReadError) as err:
            raise DocumentProcessingError("pdf_encrypted") from err
        except Exception as err:
            raise DocumentProcessingError("pdf_encrypted") from err

    try:
        page_count = len(reader.pages)
    except Exception as err:
        raise DocumentProcessingError("file_corrupt") from err

    if page_count > limits.max_pages:
        raise DocumentProcessingError("too_many_pages")

    pages: list[str] = []
    try:
        for page in reader.pages:
            extracted = page.extract_text() or ""
            pages.append(extracted)
    except PdfReadError as err:
        raise DocumentProcessingError("file_corrupt") from err
    except Exception as err:
        raise DocumentProcessingError("file_corrupt") from err

    return pages, page_count


def extract_pdf_text(path: Path, limits: DocumentLimits) -> tuple[str, int]:
    """Extract text from every PDF page, preserving page order."""
    pages, page_count = extract_pdf_pages(path, limits)
    return "\n".join(pages), page_count


def extract_docx_text(path: Path) -> str:
    """Extract paragraphs and table cells from a DOCX file in document order."""
    try:
        from docx import Document
        from docx.oxml.table import CT_Tbl
        from docx.oxml.text.paragraph import CT_P
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except Exception as exc:
        raise DocumentProcessingError("docx_unreadable") from exc

    try:
        document = Document(str(path))
    except Exception as exc:
        raise DocumentProcessingError("docx_unreadable") from exc

    parts: list[str] = []
    body = document.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            paragraph = Paragraph(child, document)
            value = paragraph.text.strip()
            if value:
                parts.append(value)
        elif isinstance(child, CT_Tbl):
            table = Table(child, document)
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    parts.append(" ".join(cells))
    return "\n".join(parts)


def extract_txt_text(path: Path) -> str:
    """Decode a text file as UTF-8-SIG, UTF-8, then Windows-1251."""
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            decoded = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if encoding == "cp1251" and not _cp1251_looks_valid(decoded):
            continue
        return decoded
    raise DocumentProcessingError("txt_encoding")


def _cp1251_looks_valid(text: str) -> bool:
    if not text:
        return True
    replacement = text.count("\ufffd")
    if replacement:
        return False
    letters = len(_CYRILLIC.findall(text)) + len(_LATIN.findall(text))
    return letters > 0 or not any(ord(char) > 127 for char in text[:400])


def extract_text(path: Path, kind: str, limits: DocumentLimits) -> ExtractedDocument:
    """Extract, normalize, and validate text for a known document kind."""
    pages: int | None = None
    if kind == "pdf":
        raw_text, pages = extract_pdf_text(path, limits)
    elif kind == "docx":
        raw_text = extract_docx_text(path)
    elif kind == "txt":
        raw_text = extract_txt_text(path)
    else:
        raise DocumentProcessingError("unsupported_format")

    normalized = normalize_extracted_text(raw_text)
    chars = len(normalized)
    if chars > limits.max_chars:
        logger.warning(
            "scenario=document action=too_long kind=%s pages=%s chars=%s",
            kind,
            pages,
            chars,
        )
        raise DocumentProcessingError("document_too_long")
    if chars < limits.min_text_chars:
        logger.warning(
            "scenario=document action=no_text kind=%s pages=%s chars=%s",
            kind,
            pages,
            chars,
        )
        if kind == "pdf":
            raise DocumentProcessingError("pdf_scanned")
        raise DocumentProcessingError("no_text")
    chunks = split_document_text(normalized, limits.chunk_chars, limits.min_text_chars)
    if len(chunks) > limits.max_chunks:
        logger.warning(
            "scenario=document action=too_many_chunks kind=%s chunks=%s",
            kind,
            len(chunks),
        )
        raise DocumentProcessingError("too_many_chunks")
    logger.info(
        "scenario=document action=extracted kind=%s pages=%s chars=%s chunks=%s",
        kind,
        pages,
        chars,
        len(chunks),
    )
    return ExtractedDocument(text=normalized, kind=kind, pages=pages, chars=chars)
