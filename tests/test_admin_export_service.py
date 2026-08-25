"""Safe CSV and log export tests."""

from __future__ import annotations

import csv
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.database.repository import UserExportRow
from app.services.admin_export_service import (
    AdminExportError,
    CSV_HEADERS,
    allowed_log_files,
    create_log_snapshot,
    create_logs_archive,
    write_clients_csv,
)

FAKE_OPENAI_SECRET = "sk-test-admin-export-redaction-000000"
FAKE_BOT_SECRET = "123456789:AA-test-admin-export-token-000000000"


def _row(
    telegram_id: int,
    language: str,
    created: datetime,
) -> UserExportRow:
    return UserExportRow(
        telegram_id=telegram_id,
        interface_language=language,
        created_at=created,
        updated_at=created,
    )


def test_empty_csv_has_bom_and_stable_headers(tmp_path: Path) -> None:
    path = tmp_path / "clients.csv"
    assert write_clients_csv([], path) == 0
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows == [list(CSV_HEADERS)]


def test_csv_rows_are_sorted_and_only_approved_columns_exist(tmp_path: Path) -> None:
    early = datetime(2026, 1, 1, tzinfo=timezone.utc)
    late = datetime(2026, 2, 1, tzinfo=timezone.utc)
    rows = [
        _row(303, "it", late),
        _row(202, "en", early),
        _row(101, "ru", early),
    ]
    path = tmp_path / "clients.csv"
    assert write_clients_csv(rows, path) == 3
    with path.open(encoding="utf-8-sig", newline="") as handle:
        exported = list(csv.DictReader(handle))
    assert list(exported[0]) == list(CSV_HEADERS)
    assert [item["telegram_id"] for item in exported] == ["101", "202", "303"]
    content = path.read_text(encoding="utf-8-sig")
    for forbidden in ("transcription", "translation", "summary", "document_text"):
        assert forbidden not in content


@pytest.mark.parametrize("dangerous", ["=1+1", "+SUM(A1:A2)", "-2+3", "@cmd"])
def test_csv_formula_injection_is_prefixed(
    tmp_path: Path,
    dangerous: str,
) -> None:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    path = tmp_path / "clients.csv"
    write_clients_csv([_row(101, dangerous, now)], path)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert row["interface_language"] == f"'{dangerous}"


def test_current_log_snapshot_is_redacted_and_original_unchanged(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    original = logs / "voicelingua.log"
    original_text = (
        f"key={FAKE_OPENAI_SECRET}\n"
        f"token={FAKE_BOT_SECRET}\n"
        f"Authorization: Bearer {FAKE_OPENAI_SECRET}\n"
        "password=plain-test-secret\n"
        "normal line\n"
    )
    original.write_text(original_text, encoding="utf-8")
    snapshot = tmp_path / "snapshot.log"
    create_log_snapshot(
        log_dir=logs,
        log_file="voicelingua.log",
        output_path=snapshot,
        known_secrets=(FAKE_OPENAI_SECRET, FAKE_BOT_SECRET),
    )
    cleaned = snapshot.read_text(encoding="utf-8")
    assert FAKE_OPENAI_SECRET not in cleaned
    assert FAKE_BOT_SECRET not in cleaned
    assert "plain-test-secret" not in cleaned
    assert "[REDACTED]" in cleaned
    assert original.read_text(encoding="utf-8") == original_text
    assert snapshot != original


def test_logs_zip_contains_only_strict_allowed_logs(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "voicelingua.log").write_text("current", encoding="utf-8")
    (logs / "voicelingua.log.1").write_text("rotated 1", encoding="utf-8")
    (logs / "voicelingua.log.2").write_text("rotated 2", encoding="utf-8")
    (logs / "voicelingua.log.bad").write_text("not allowed", encoding="utf-8")
    (logs / ".env").write_text("SECRET=do-not-add", encoding="utf-8")
    (logs / "voicelingua.db").write_bytes(b"sqlite")
    archive_path = tmp_path / "logs.zip"
    result = create_logs_archive(
        log_dir=logs,
        log_file="voicelingua.log",
        output_path=archive_path,
    )
    assert result.files_count == 3
    with zipfile.ZipFile(result.path) as archive:
        assert archive.namelist() == [
            "voicelingua.log",
            "voicelingua.log.1",
            "voicelingua.log.2",
        ]
        joined = "\n".join(archive.namelist())
        assert ".env" not in joined
        assert ".db" not in joined
        assert all(".." not in name and "/" not in name for name in archive.namelist())
    assert list(tmp_path.glob("snapshot_*.log")) == []


def test_path_traversal_log_name_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(AdminExportError) as error:
        allowed_log_files(tmp_path, "../voicelingua.log")
    assert error.value.code == "invalid_log_path"


def test_symlink_log_is_excluded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    link = logs / "voicelingua.log"
    link.write_text("must be excluded", encoding="utf-8")
    original_is_symlink = Path.is_symlink

    def fake_is_symlink(path: Path) -> bool:
        if path == link:
            return True
        return original_is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    assert allowed_log_files(logs, "voicelingua.log") == []


def test_empty_logs_folder_and_size_limit(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    with pytest.raises(AdminExportError) as missing:
        create_logs_archive(
            log_dir=logs,
            log_file="voicelingua.log",
            output_path=tmp_path / "logs.zip",
        )
    assert missing.value.code == "logs_not_found"

    (logs / "voicelingua.log").write_text("1234567890", encoding="utf-8")
    with pytest.raises(AdminExportError) as too_large:
        create_log_snapshot(
            log_dir=logs,
            log_file="voicelingua.log",
            output_path=tmp_path / "snapshot.log",
            max_bytes=4,
        )
    assert too_large.value.code == "file_too_large"
