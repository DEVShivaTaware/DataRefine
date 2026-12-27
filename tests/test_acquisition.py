"""Small, synthetic checks for lossless conversion and safe inputs."""

import csv
import json
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook

from datarefine.acquisition import convert_workbook, sha256_file, write_metadata
from datarefine.config import Settings
from datarefine.validation import (
    EXPECTED_COLUMNS,
    InputValidationError,
    validate_csv_file,
    validate_input_file,
    validate_workbook_file,
)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Keep every synthetic input and output in a temporary directory."""

    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    return Settings(
        project_root=tmp_path,
        raw_dir=raw,
        processed_dir=tmp_path / "data" / "processed",
        rejected_dir=tmp_path / "data" / "rejected",
        reports_dir=tmp_path / "reports",
        logs_dir=tmp_path / "logs",
        max_input_file_size_bytes=1024 * 1024,
    )


def make_workbook(
    path: Path,
    sheets: list[tuple[str, list[list[object]]]],
    headers: tuple[str, ...] = EXPECTED_COLUMNS,
) -> None:
    """Create a fixture workbook with explicitly ordered source rows."""

    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets:
        sheet = book.create_sheet(name)
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
    book.save(path)


def test_valid_multi_sheet_conversion_preserves_records(settings: Settings) -> None:
    """Convert both sheets without dropping duplicates or changing raw values."""

    workbook = settings.raw_dir / "source.xlsx"
    first = [
        ["000001", "00123", "Mixed Case", -2, datetime(2009, 12, 1, 8), 0, None, "UK"],
        ["000001", "00123", "Mixed Case", -2, datetime(2009, 12, 1, 8), 0, None, "UK"],
    ]
    second = [[123456, "A1", None, 0, datetime(2010, 12, 1), 1.5, 42, "US"]]
    make_workbook(workbook, [("Year A", first), ("Year B", second)])
    before = sha256_file(workbook)

    result = convert_workbook(settings, workbook)
    metadata_path = settings.reports_dir / "quality" / "dataset_metadata.json"
    write_metadata(result, metadata_path)

    assert result.worksheet_counts == {"Year A": 2, "Year B": 1}
    assert result.combined_count == 3
    assert validate_csv_file(result.csv_path, settings.raw_dir, 1024 * 1024) == 3
    assert sha256_file(workbook) == before
    with result.csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0] == rows[1]
    assert rows[0]["Invoice"] == "000001"
    assert rows[0]["StockCode"] == "00123"
    assert rows[0]["Description"] == "Mixed Case"
    assert rows[0]["Quantity"] == "-2"
    assert rows[0]["Price"] == "0"
    assert rows[0]["Customer ID"] == ""
    assert rows[0]["InvoiceDate"] == "2009-12-01 08:00:00"
    assert rows[2]["Invoice"] == "123456"
    assert rows[2]["Customer ID"] == "42"
    assert rows[2]["Quantity"] == "0"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["combined_record_count"] == 3
    assert metadata["original_sha256"] == before
    assert metadata["generated_csv_sha256"] == sha256_file(result.csv_path)


def test_single_sheet_conversion(settings: Settings) -> None:
    """One transaction sheet is sufficient to produce a complete CSV."""

    workbook = settings.raw_dir / "single.xlsx"
    make_workbook(workbook, [("Year A", [["1", "A", None, 1, None, 2, None, "UK"]])])

    result = convert_workbook(settings, workbook)

    assert result.worksheet_counts == {"Year A": 1}
    assert result.combined_count == 1


def test_missing_and_duplicate_columns(settings: Settings) -> None:
    """Reject worksheet schema errors without publishing a CSV."""

    workbook = settings.raw_dir / "bad.xlsx"
    make_workbook(workbook, [("Year A", [])], headers=EXPECTED_COLUMNS[:-1])
    with pytest.raises(InputValidationError, match="schema"):
        convert_workbook(settings, workbook)
    assert not (settings.raw_dir / "online_retail_ii.csv").exists()

    duplicate = EXPECTED_COLUMNS[:-1] + ("Invoice",)
    make_workbook(workbook, [("Year A", [])], headers=duplicate)
    with pytest.raises(InputValidationError, match="Duplicate"):
        convert_workbook(settings, workbook)


def test_invalid_extension_empty_and_oversized(settings: Settings) -> None:
    """Reject unsupported, empty, and over-limit workbook inputs."""

    invalid = settings.raw_dir / "source.txt"
    invalid.write_text("example", encoding="utf-8")
    with pytest.raises(InputValidationError, match="extension"):
        validate_workbook_file(invalid, settings.raw_dir, 1024)

    empty = settings.raw_dir / "empty.xlsx"
    empty.touch()
    with pytest.raises(InputValidationError, match="empty"):
        validate_workbook_file(empty, settings.raw_dir, 1024)

    oversized = settings.raw_dir / "large.xlsx"
    oversized.write_bytes(b"x" * 11)
    with pytest.raises(InputValidationError, match="size limit"):
        validate_workbook_file(oversized, settings.raw_dir, 10)


def test_csv_errors_and_duplicate_headers(settings: Settings) -> None:
    """Reject malformed CSV data and duplicate header names."""

    path = settings.raw_dir / "bad.csv"
    path.write_text(",".join(EXPECTED_COLUMNS) + '\n"unclosed', encoding="utf-8")
    with pytest.raises(InputValidationError, match="structure"):
        validate_csv_file(path, settings.raw_dir, 1024)

    duplicate = EXPECTED_COLUMNS[:-1] + ("Invoice",)
    path.write_text(",".join(duplicate) + "\n", encoding="utf-8")
    with pytest.raises(InputValidationError, match="Duplicate"):
        validate_csv_file(path, settings.raw_dir, 1024)

    path.write_bytes(b"\xff\xfe")
    with pytest.raises(InputValidationError, match="encoding or structure"):
        validate_csv_file(path, settings.raw_dir, 1024)


def test_path_traversal_and_missing_file(settings: Settings) -> None:
    """Constrain source paths to raw data and report absent files."""

    outside = settings.raw_dir.parent / "outside.xlsx"
    outside.write_bytes(b"content")
    with pytest.raises(InputValidationError, match="traversal"):
        validate_input_file(settings.raw_dir / ".." / "outside.xlsx", settings.raw_dir, (".xlsx",), 1024)

    with pytest.raises(InputValidationError, match="does not exist"):
        validate_input_file(settings.raw_dir / "missing.xlsx", settings.raw_dir, (".xlsx",), 1024)


def test_symlink_cannot_escape_raw_directory(settings: Settings) -> None:
    """A link inside raw cannot point to a file outside the approved directory."""

    outside = settings.project_root / "outside.xlsx"
    outside.write_bytes(b"content")
    link = settings.raw_dir / "linked.xlsx"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Creating symlinks is unavailable on this host")

    assert link.is_symlink() and link.resolve(strict=True) == outside.resolve(
        strict=True
    )
    with pytest.raises(
        InputValidationError, match="^Input links and junctions are not allowed$"
    ) as error:
        validate_input_file(link, settings.raw_dir, (".xlsx",), 1024)
    assert error.value.code == "path"


def test_failed_conversion_cleans_temporary_csv(settings: Settings) -> None:
    """A late formula error leaves no partial CSV behind."""

    workbook = settings.raw_dir / "formula.xlsx"
    make_workbook(
        workbook,
        [
            ("Year A", [["1", "A", "ok", 1, None, 1, None, "UK"]]),
            ("Year B", [["2", "B", "bad", "=1+1", None, 1, None, "UK"]]),
        ],
    )

    with pytest.raises(InputValidationError, match="formula"):
        convert_workbook(settings, workbook)

    assert not (settings.raw_dir / "online_retail_ii.csv").exists()
    assert not list(settings.raw_dir.glob(".conversion-*.csv"))


def test_workbook_capture_preserves_binary_bytes(settings: Settings) -> None:
    """A text round trip would alter invalid UTF-8, mixed EOLs and Unicode separators."""
    import zipfile

    from datarefine.acquisition import WORKBOOK_NAME, acquire_workbook
    from datarefine.tabular.source import capture, read

    source = settings.raw_dir / WORKBOOK_NAME
    make_workbook(source, [("Data", [["1", "A", "item", 2, None, 1, None, "UK"]])])
    with zipfile.ZipFile(source, "a") as book:
        book.comment = b"\xff\x80\r\n\r\n\n\xe2\x80\xa8\xe2\x80\xa9"
    baseline = source.read_bytes()
    snapshot = settings.project_root / "snapshot.xlsx"
    assert acquire_workbook(settings)[0] == source
    assert capture(source, snapshot, delay=0) == sha256_file(source)
    assert read(snapshot, {"sheet": 0}, True)[0]["worksheet"] == "Data"
    assert source.read_bytes() == snapshot.read_bytes() == baseline


def test_text_rewrite_cannot_replace_existing_csv(settings: Settings) -> None:
    """Model the incident on a synthetic workbook without opening any live outputs."""
    import zipfile

    from datarefine.acquisition import CSV_NAME, WORKBOOK_NAME, acquire_workbook

    source = settings.raw_dir / WORKBOOK_NAME
    make_workbook(source, [("Data", [["1", "A", "item", 2, None, 1, None, "UK"]])])
    with zipfile.ZipFile(source, "a") as book:
        book.comment = b"\xff\r\n\r\n\n\xe2\x80\xa8\xe2\x80\xa9"
    result = convert_workbook(settings, source)
    csv_path = settings.raw_dir / CSV_NAME
    before = csv_path.read_bytes()
    text = source.read_bytes().decode("utf-8", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
    damaged = text.replace("\u2028", "").replace("\u2029", "").encode()
    source.write_bytes(damaged)
    assert sha256_file(source) != result.workbook_sha256
    with pytest.raises(InputValidationError, match="format"):
        acquire_workbook(settings)
    with pytest.raises(InputValidationError, match="format"):
        convert_workbook(settings, source)
    assert csv_path.read_bytes() == before
    assert source.read_bytes() == damaged


def test_valid_zip_with_changed_bytes_fails_identity(settings: Settings) -> None:
    """A parseable workbook of identical size still needs the original checksum."""
    import zipfile

    from datarefine.acquisition import WORKBOOK_NAME
    from datarefine.pipeline_state import validate_stage

    source = settings.raw_dir / WORKBOOK_NAME
    make_workbook(source, [("Data", [["1", "A", "item", 2, None, 1, None, "UK"]])])
    with zipfile.ZipFile(source, "a") as book:
        book.comment = b"version A"
    result = convert_workbook(settings, source)
    write_metadata(result, settings.reports_dir / "quality/dataset_metadata.json")
    assert validate_stage("acquisition", settings)["original_sha256"] == result.workbook_sha256
    with zipfile.ZipFile(source, "a") as book:
        book.comment = b"version B"
    assert source.stat().st_size == result.workbook_size
    with zipfile.ZipFile(source) as book:
        assert book.testzip() is None
    with pytest.raises(ValueError, match="checksum"):
        validate_stage("acquisition", settings)
    assert sha256_file(result.csv_path) == result.csv_sha256
