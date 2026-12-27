"""Synthetic, independently calculated checks for centralized audit behavior."""

import csv
import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import pytest

from datarefine.acquisition import sha256_file
from datarefine.audit import (
    AuditError,
    _csv_content,
    _publish_reports,
    audit_dataset,
    percentage,
    reconcile_finances,
    reconcile_positions,
)
from datarefine.cleaning.models import CleaningOptions
from datarefine.cleaning.pipeline import run_cleaning
from datarefine.config import Settings
from datarefine.profiling_extended import profile_dataset
from datarefine.validation import EXPECTED_COLUMNS


def _fixture(tmp_path: Path, policy: str = "flag") -> Settings:
    raw = tmp_path / "data" / "raw"
    reports = tmp_path / "reports" / "quality"
    raw.mkdir(parents=True)
    reports.mkdir(parents=True)
    settings = Settings(
        project_root=tmp_path, raw_dir=raw,
        processed_dir=tmp_path / "data" / "processed",
        rejected_dir=tmp_path / "data" / "rejected",
        reports_dir=tmp_path / "reports", logs_dir=tmp_path / "logs",
        max_input_file_size_bytes=1024 * 1024,
    )
    source = raw / "sample.csv"
    first = ["1", "00001", " Widget  Name ", "2", "2009-12-01 08:00:00", "1.25", "00123", "UK"]
    rows = [
        first, first,
        ["2", "00001", "", "1", "2009-12-01 09:00:00", "0.50", "", "UK"],
        ["3", "00002", "Other", "NaN", "bad", "1", "00007", "UK"],
    ]
    with source.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(EXPECTED_COLUMNS)
        writer.writerows(rows)
    workbook = raw / "original.xlsx"
    workbook.write_bytes(b"synthetic fixture")
    source_sha = sha256_file(source)
    metadata = {
        "generated_csv_filename": source.name,
        "generated_csv_sha256": source_sha,
        "combined_record_count": len(rows),
        "original_filename": workbook.name,
        "original_sha256": sha256_file(workbook),
    }
    (reports / "dataset_metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    profile = profile_dataset(settings, source, source_sha, len(rows))
    (reports / "quality_profile.json").write_text(json.dumps(profile), encoding="utf-8")
    result = run_cleaning(settings, CleaningOptions(policy), b"k" * 32)
    run_id = "synthetic-cleaning-run"
    sha_processed = sha256_file(result.processed_path)
    sha_rejected = sha256_file(result.rejected_path)
    cleaning = {
        "generated_at_utc": "2026-01-01T00:00:00+00:00",
        "cleaning_run_id": run_id,
        "source_sha256": source_sha,
        "processed_sha256": sha_processed,
        "rejected_sha256": sha_rejected,
        "cleaning_configuration": {"duplicate_policy": policy, "iqr_multiplier": 1.5},
        "duplicate_policy": policy,
        "input_rows": result.input_rows,
        "retained_rows": result.retained_rows,
        "quarantined_rows": result.quarantined_rows,
        "removed_rows": result.removed_rows,
        "missing_customer_rows": result.missing_customer_rows,
        "missing_description_before": result.missing_description_before,
        "missing_description_after": result.missing_description_after,
        "descriptions_recovered": result.descriptions_recovered,
        "distinct_customer_keys": result.distinct_customer_keys,
        "duplicate_flags": result.duplicate_flags,
        "classification_counts": result.classification_counts,
        "quantity_outliers": result.quantity_outliers,
        "price_outliers": result.price_outliers,
        "retained_line_amount_total": str(result.retained_total),
        "execution_duration_seconds": result.duration_seconds,
        "operations": [item.to_dict() for item in result.operations],
    }
    comparison = {
        "cleaning_run_id": run_id,
        "source_sha256": source_sha,
        "processed_sha256": sha_processed,
        "rejected_sha256": sha_rejected,
        "flag": {"rows": result.flag_valid_rows, "signed_line_amount_total": str(result.flag_total)},
        "remove": {"rows": result.remove_valid_rows, "signed_line_amount_total": str(result.remove_total)},
        "duplicate_rows_after_first": result.duplicate_flags,
        "difference_signed_line_amount": str(result.flag_total - result.remove_total),
    }
    (reports / "cleaning_operations.json").write_text(json.dumps(cleaning), encoding="utf-8")
    (reports / "duplicate_policy_comparison.json").write_text(json.dumps(comparison), encoding="utf-8")
    return settings


def _rewrite_output(settings: Settings, filename: str, transform) -> None:
    path = (settings.processed_dir if filename == "cleaned_retail.csv" else settings.rejected_dir) / filename
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames
        rows = list(reader)
    transformed = transform(rows)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(transformed)
    reports = settings.reports_dir / "quality"
    for name in ("cleaning_operations.json", "duplicate_policy_comparison.json"):
        report = reports / name
        content = json.loads(report.read_text(encoding="utf-8"))
        content["processed_sha256" if filename == "cleaned_retail.csv" else "rejected_sha256"] = sha256_file(path)
        report.write_text(json.dumps(content), encoding="utf-8")


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_percentage_and_decimal_reconciliation() -> None:
    assert percentage(3, 4) == "75.00"
    assert percentage(0, 0) is None
    assert reconcile_finances(Decimal("1.30"), Decimal("1.00"), Decimal("0.20"), Decimal("0.10")) == 0
    with pytest.raises(AuditError, match="amounts"):
        reconcile_finances(Decimal("1.30"), Decimal("1.00"), Decimal("0.20"), Decimal("0.09"))
    with pytest.raises(AuditError, match="percentage"):
        percentage(2, 1)


def test_empty_and_disjoint_position_reconciliation() -> None:
    assert reconcile_positions(bytearray(1), 0) == {"retained": 0, "quarantined": 0, "removed": 0}
    assert reconcile_positions(bytearray([0, 1, 2, 0]), 3) == {"retained": 1, "quarantined": 1, "removed": 1}


def test_full_synthetic_audit_and_privacy(tmp_path: Path) -> None:
    settings = _fixture(tmp_path)
    summary = audit_dataset(settings)
    assert summary["row_reconciliation"] == {"raw": 4, "retained": 3, "quarantined": 1, "removed": 0, "passed": True}
    assert summary["financial_reconciliation"]["raw_valid_signed_line_amount"] == "5.50"
    assert Decimal(summary["financial_reconciliation"]["difference"]) == 0
    assert summary["missing_values"]["descriptions_recovered"] == 1
    assert summary["quality_indicators"]["missing_description_recovery"]["percentage"] == "100.00"
    assert summary["operation_count"] == 14
    reports = settings.reports_dir / "quality"
    log = list(csv.DictReader((reports / "cleaning_log.csv").open(encoding="utf-8", newline="")))
    assert len(log) == 14
    assert [int(row["step_number"]) for row in log] == list(range(1, 15))
    assert log[5]["rows_modified"] == "2"
    customer_keys = {
        row["customer_key"]
        for path in (settings.processed_dir / "cleaned_retail.csv", settings.rejected_dir / "quarantined_retail.csv")
        for row in _read_csv(path)
        if row["customer_key"]
    }
    for name in ("cleaning_log.csv", "cleaned_profile.json", "before_after_comparison.csv", "cleaning_summary.json", "data_quality_report.md"):
        body = (reports / name).read_text(encoding="utf-8")
        assert "k" * 32 not in body
        assert all(key not in body for key in customer_keys)


def test_remove_policy_reconciles_excluded_amount(tmp_path: Path) -> None:
    settings = _fixture(tmp_path, "remove")
    summary = audit_dataset(settings)
    assert summary["row_reconciliation"]["removed"] == 1
    assert summary["financial_reconciliation"]["processed_signed_line_amount"] == "3.00"
    assert summary["financial_reconciliation"]["removed_signed_line_amount"] == "2.50"
    assert Decimal(summary["financial_reconciliation"]["difference"]) == 0


def test_stale_output_fails_without_replacing_valid_reports(tmp_path: Path) -> None:
    settings = _fixture(tmp_path)
    audit_dataset(settings)
    report = settings.reports_dir / "quality" / "cleaning_summary.json"
    before = report.read_bytes()
    with (settings.processed_dir / "cleaned_retail.csv").open("a", encoding="utf-8") as handle:
        handle.write("\n")
    with pytest.raises(AuditError, match="metadata"):
        audit_dataset(settings)
    assert report.read_bytes() == before


def test_missing_row_and_duplicate_lineage_fail(tmp_path: Path) -> None:
    settings = _fixture(tmp_path)
    _rewrite_output(settings, "cleaned_retail.csv", lambda rows: rows[:-1])
    with pytest.raises(AuditError, match="Removed row"):
        audit_dataset(settings)
    settings = _fixture(tmp_path / "second")

    def duplicate_id(rows):
        rows[1]["transaction_line_id"] = rows[0]["transaction_line_id"]
        return rows

    _rewrite_output(settings, "cleaned_retail.csv", duplicate_id)
    with pytest.raises(AuditError, match="identifier"):
        audit_dataset(settings)


def test_overlapping_exclusion_and_financial_mismatch_fail(tmp_path: Path) -> None:
    settings = _fixture(tmp_path)
    processed = settings.processed_dir / "cleaned_retail.csv"
    with processed.open("r", encoding="utf-8", newline="") as handle:
        copied = next(csv.DictReader(handle))

    def overlap(rows):
        rows.append({**copied, "quarantine_reason": "invalid_quantity"})
        return rows

    _rewrite_output(settings, "quarantined_retail.csv", overlap)
    with pytest.raises(AuditError, match="Overlapping"):
        audit_dataset(settings)
    settings = _fixture(tmp_path / "money")

    def wrong_amount(rows):
        rows[0]["line_amount"] = "999.00"
        return rows

    _rewrite_output(settings, "cleaned_retail.csv", wrong_amount)
    with pytest.raises(AuditError, match="line amount"):
        audit_dataset(settings)


def test_wrong_source_checksum_and_atomic_publish(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _fixture(tmp_path)
    metadata = settings.reports_dir / "quality" / "dataset_metadata.json"
    content = json.loads(metadata.read_text(encoding="utf-8"))
    content["generated_csv_sha256"] = "0" * 64
    metadata.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(AuditError, match="Source identity"):
        audit_dataset(settings)
    directory = tmp_path / "atomic"
    directory.mkdir()
    (directory / "first.txt").write_text("old", encoding="utf-8")
    actual_replace = __import__("os").replace
    calls = 0

    def fail_second(source: Path, target: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("simulated publish failure")
        actual_replace(source, target)

    monkeypatch.setattr("datarefine.audit.os.replace", fail_second)
    with pytest.raises(OSError, match="simulated"):
        _publish_reports(directory, {"first.txt": "new", "second.txt": "new"})
    assert (directory / "first.txt").read_text(encoding="utf-8") == "old"
    assert not (directory / "second.txt").exists()


def test_formula_safe_report_text_and_cli_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    content = _csv_content(("metric", "raw_value"), [{"metric": "=SUM(1,2)", "raw_value": 3}])
    parsed = next(csv.DictReader(content.splitlines()))
    assert parsed == {"metric": "'=SUM(1,2)", "raw_value": "3"}
    script = Path(__file__).resolve().parents[1] / "scripts" / "audit_dataset.py"
    spec = importlib.util.spec_from_file_location("audit_dataset_cli_test", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def invalid_settings() -> None:
        raise ValueError("synthetic failure")

    monkeypatch.setattr(module, "load_settings", invalid_settings)
    assert module.main() == 3
