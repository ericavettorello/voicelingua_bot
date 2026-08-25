"""Safe administrative CSV and log exports."""

from __future__ import annotations

import csv
import logging
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.database.repository import UserExportRow
from app.logging_config import redact_secrets

CSV_HEADERS = ("telegram_id", "interface_language", "created_at", "updated_at")
DEFAULT_MAX_EXPORT_BYTES = 100 * 1024 * 1024
_FORMULA_PREFIXES = ("=", "+", "-", "@")
_GENERIC_SECRET_PATTERN = re.compile(
    r"(?i)\b(api[_-]?key|token|secret|password)\b(\s*[:=]\s*)([^\s,;]+)"
)


class AdminExportError(RuntimeError):
    """Safe administrative export failure with a localized handler code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class LogsArchiveResult:
    path: Path
    files_count: int
    size: int


def _csv_safe(value: object) -> str:
    text = "" if value is None else str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def _datetime_value(value: object) -> str:
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        return str(isoformat())
    return _csv_safe(value)


def write_clients_csv(rows: list[UserExportRow], output_path: Path) -> int:
    """Write approved user fields with UTF-8 BOM and Excel-safe values."""
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(CSV_HEADERS)
            ordered_rows = sorted(
                rows,
                key=lambda row: (row.created_at, row.telegram_id),
            )
            for row in ordered_rows:
                writer.writerow(
                    (
                        _csv_safe(row.telegram_id),
                        _csv_safe(row.interface_language),
                        _csv_safe(_datetime_value(row.created_at)),
                        _csv_safe(_datetime_value(row.updated_at)),
                    )
                )
    except Exception as exc:
        raise AdminExportError("csv_creation_failed") from exc
    return len(rows)


def flush_logging_handlers() -> None:
    """Flush active handlers without closing or replacing the working log."""
    for handler in logging.getLogger().handlers:
        try:
            handler.flush()
        except Exception:
            continue


def _validate_log_basename(log_file: str) -> str:
    candidate = Path(log_file)
    if (
        not log_file
        or candidate.name != log_file
        or candidate.is_absolute()
        or "/" in log_file
        or "\\" in log_file
    ):
        raise AdminExportError("invalid_log_path")
    return log_file


def allowed_log_files(log_dir: Path, log_file: str) -> list[Path]:
    """Return regular, non-symlink log files matching one strict basename."""
    base_name = _validate_log_basename(log_file)
    directory = Path(log_dir).resolve()
    if not directory.is_dir():
        return []
    pattern = re.compile(rf"^{re.escape(base_name)}(?:\.\d+)?$")
    allowed: list[tuple[int, Path]] = []
    for candidate in directory.iterdir():
        if not pattern.fullmatch(candidate.name):
            continue
        if candidate.is_symlink() or not candidate.is_file():
            continue
        try:
            resolved = candidate.resolve(strict=True)
        except OSError:
            continue
        if resolved.parent != directory:
            continue
        suffix = 0 if candidate.name == base_name else int(candidate.name.rsplit(".", 1)[1])
        allowed.append((suffix, resolved))
    return [path for _suffix, path in sorted(allowed, key=lambda item: item[0])]


def _redact_snapshot_text(text: str, known_secrets: tuple[str, ...]) -> str:
    redacted = redact_secrets(text, known_secrets)
    return _GENERIC_SECRET_PATTERN.sub(r"\1\2[REDACTED]", redacted)


def create_log_snapshot(
    *,
    log_dir: Path,
    log_file: str,
    output_path: Path,
    known_secrets: tuple[str, ...] = (),
    max_bytes: int = DEFAULT_MAX_EXPORT_BYTES,
) -> Path:
    """Create a redacted snapshot of the configured current log only."""
    flush_logging_handlers()
    base_name = _validate_log_basename(log_file)
    matches = allowed_log_files(log_dir, base_name)
    source = next((path for path in matches if path.name == base_name), None)
    if source is None:
        raise AdminExportError("log_not_found")
    try:
        if source.stat().st_size > max_bytes:
            raise AdminExportError("file_too_large")
        text = source.read_text(encoding="utf-8", errors="replace")
        redacted = _redact_snapshot_text(text, known_secrets)
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(redacted, encoding="utf-8")
    except AdminExportError:
        raise
    except Exception as exc:
        raise AdminExportError("log_read_failed") from exc
    return destination


def create_logs_archive(
    *,
    log_dir: Path,
    log_file: str,
    output_path: Path,
    known_secrets: tuple[str, ...] = (),
    max_bytes: int = DEFAULT_MAX_EXPORT_BYTES,
) -> LogsArchiveResult:
    """Archive only redacted current/rotated logs from the configured directory."""
    flush_logging_handlers()
    sources = allowed_log_files(log_dir, log_file)
    if not sources:
        raise AdminExportError("logs_not_found")
    total_source_size = sum(path.stat().st_size for path in sources)
    if total_source_size > max_bytes:
        raise AdminExportError("file_too_large")

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    snapshots: list[Path] = []
    try:
        for index, source in enumerate(sources):
            snapshot = destination.parent / f"snapshot_{index}.log"
            text = source.read_text(encoding="utf-8", errors="replace")
            snapshot.write_text(
                _redact_snapshot_text(text, known_secrets),
                encoding="utf-8",
            )
            snapshots.append(snapshot)
        with zipfile.ZipFile(
            destination,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
        ) as archive:
            for source, snapshot in zip(sources, snapshots, strict=True):
                archive.write(snapshot, arcname=source.name)
        size = destination.stat().st_size
        if size > max_bytes:
            destination.unlink(missing_ok=True)
            raise AdminExportError("file_too_large")
    except AdminExportError:
        raise
    except Exception as exc:
        destination.unlink(missing_ok=True)
        raise AdminExportError("zip_creation_failed") from exc
    finally:
        for snapshot in snapshots:
            snapshot.unlink(missing_ok=True)
    return LogsArchiveResult(
        path=destination,
        files_count=len(sources),
        size=size,
    )
