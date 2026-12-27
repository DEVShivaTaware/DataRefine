"""Small end-to-end checks for cleaning, reconciliation, and safe output."""

import csv
import json
from pathlib import Path

import pytest

from datarefine.acquisition import sha256_file
from datarefine.cleaning.models import CleaningOptions
from datarefine.cleaning.pipeline import CleaningError, run_cleaning
from datarefine.config import Settings
from datarefine.profiling_extended import profile_dataset
from datarefine.validation import EXPECTED_COLUMNS


def _fixture(tmp_path: Path) -> Settings:
    """Write synthetic source and matching verification reports."""

    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    reports = tmp_path / "reports" / "quality"
    reports.mkdir(parents=True)
    settings = Settings(
        project_root=tmp_path, raw_dir=raw,
        processed_dir=tmp_path / "data" / "processed",
        rejected_dir=tmp_path / "data" / "rejected",
        reports_dir=tmp_path / "reports", logs_dir=tmp_path / "logs",
        max_input_file_size_bytes=1024 * 1024,
    )
    path = raw / "sample.csv"
    first = ["C1", "00001", " Widget  Name ", "-2", "2009-12-01 08:00:00", "1.25", "00123", "UK"]
    rows = [
        first, first,
        ["2", "00001", "", "1", "2009-12-01 08:00:00", "0", "", "UK"],
        ["3", "POST", "", "1", "2009-12-01 08:00:00", "-0.10", "00045", "UK"],
        ["4", "00001", "Widget Name", "2.5", "2009-12-01 08:00:00", "1", "00999", "UK"],
        ["5", "00002", "Alpha", "1", "2009-12-01 08:00:00", "1", "", "UK"],
        ["6", "00002", "Beta", "1", "2009-12-01 08:00:00", "1", "", "UK"],
        ["7", "00002", "", "1", "2009-12-01 08:00:00", "1", "", "UK"],
        ["8", "00003", "NA", "1", "2009-12-01 08:00:00", "1", "", "UK"],
        ["9", "00003", "", "1", "2009-12-01 08:00:00", "1", "", "UK"],
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(EXPECTED_COLUMNS)
        writer.writerows(rows)
    source_hash = sha256_file(path)
    (reports / "dataset_metadata.json").write_text(
        json.dumps({"generated_csv_filename": path.name, "generated_csv_sha256": source_hash, "combined_record_count": len(rows)}),
        encoding="utf-8",
    )
    profile = profile_dataset(settings, path, source_hash, len(rows))
    (reports / "quality_profile.json").write_text(json.dumps(profile), encoding="utf-8")
    return settings


def _read(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_flag_remove_error_and_repeatability(tmp_path: Path) -> None:
    """Check default retention, privacy, exact duplicates, and policy changes."""

    settings = _fixture(tmp_path)
    key = b"k" * 32
    source = settings.raw_dir / "sample.csv"
    before = sha256_file(source)
    flagged = run_cleaning(settings, CleaningOptions(), key)
    processed = _read(flagged.processed_path)
    rejected = _read(flagged.rejected_path)
    assert (flagged.input_rows, flagged.retained_rows, flagged.quarantined_rows, flagged.removed_rows) == (10, 9, 1, 0)
    assert flagged.duplicate_flags == 1
    assert flagged.flag_valid_rows == 9
    assert flagged.remove_valid_rows == 8
    assert processed[0]["transaction_line_id"] != processed[1]["transaction_line_id"]
    assert processed[1]["is_exact_duplicate"] == "true"
    assert processed[0]["invoice_number"] == "C1"
    assert processed[0]["stock_code"] == "00001"
    assert processed[0]["description"] == "Widget Name"
    assert processed[0]["line_amount"] == "-2.50"
    assert processed[0]["customer_key"] == processed[1]["customer_key"]
    assert processed[0]["has_negative_quantity"] == "true"
    assert processed[2]["has_zero_price"] == "true"
    assert processed[3]["has_negative_price"] == "true"
    assert processed[2]["description"] == "Widget Name"
    assert processed[2]["description_imputed"] == "true"
    assert processed[2]["missing_customer"] == "true"
    assert processed[3]["missing_description"] == "true"
    assert processed[3]["transaction_type"] == "negative_price_adjustment"
    assert processed[6]["missing_description"] == "true"
    assert processed[8]["missing_description"] == "true"
    assert processed[7]["is_placeholder_description"] == "true"
    assert "Customer ID" not in processed[0] and "Customer ID" not in rejected[0]
    assert "00999" not in flagged.rejected_path.read_text(encoding="utf-8")
    assert rejected[0]["quarantine_reason"] == "invalid_quantity"
    assert rejected[0]["customer_key"]
    assert flagged.input_rows == flagged.retained_rows + flagged.quarantined_rows + flagged.removed_rows
    assert all(item.execution_duration_seconds >= 0 for item in flagged.operations)
    first_hash = sha256_file(flagged.processed_path)
    repeated = run_cleaning(settings, CleaningOptions(), key)
    assert sha256_file(repeated.processed_path) == first_hash
    assert sha256_file(source) == before

    removed = run_cleaning(settings, CleaningOptions("remove"), key)
    assert (removed.retained_rows, removed.quarantined_rows, removed.removed_rows) == (8, 1, 1)
    assert all(row["is_exact_duplicate"] == "false" for row in _read(removed.processed_path))
    stable_hash = sha256_file(removed.processed_path)
    with pytest.raises(CleaningError, match="Exact duplicate"):
        run_cleaning(settings, CleaningOptions("error"), key)
    assert sha256_file(removed.processed_path) == stable_hash
    assert not list(settings.processed_dir.glob(".cleaned-*.csv"))
    assert not list(settings.rejected_dir.glob(".quarantined-*.csv"))


def test_quarantine_multiple_essential_errors_and_source_identity(tmp_path: Path) -> None:
    """Quarantine a malformed line without exposing its original customer ID."""

    settings = _fixture(tmp_path)
    source = settings.raw_dir / "sample.csv"
    with source.open("a", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerow(
            ["", "", "Broken", "NaN", "ambiguous", "Infinity", "00007", ""]
        )
    with pytest.raises(CleaningError, match="Source does not reconcile"):
        run_cleaning(settings, CleaningOptions(), b"k" * 32)

    source_hash = sha256_file(source)
    report_dir = settings.reports_dir / "quality"
    (report_dir / "dataset_metadata.json").write_text(
        json.dumps({
            "generated_csv_filename": source.name,
            "generated_csv_sha256": source_hash,
            "combined_record_count": 11,
        }), encoding="utf-8"
    )
    profile = profile_dataset(settings, source, source_hash, 11)
    (report_dir / "quality_profile.json").write_text(
        json.dumps(profile), encoding="utf-8"
    )
    result = run_cleaning(settings, CleaningOptions(), b"k" * 32)
    rejected = _read(result.rejected_path)
    assert (result.input_rows, result.retained_rows, result.quarantined_rows) == (11, 9, 2)
    assert "missing_invoice" in rejected[-1]["quarantine_reason"]
    assert "invalid_invoice_date" in rejected[-1]["quarantine_reason"]
    assert "invalid_quantity" in rejected[-1]["quarantine_reason"]
    assert "invalid_price" in rejected[-1]["quarantine_reason"]
    assert rejected[-1]["customer_key"]
    assert "00007" not in result.rejected_path.read_text(encoding="utf-8")
