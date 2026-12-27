"""Identity validation against small synthetic artifact graphs."""

import json
from pathlib import Path

import pytest
from openpyxl import Workbook
from PIL import Image

from datarefine.acquisition import sha256_file
from datarefine.config import Settings
from datarefine.pipeline_state import OUTPUT_PATHS, validate_stage
from datarefine.validation import EXPECTED_COLUMNS


def _json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


@pytest.fixture
def artifacts(tmp_path: Path) -> Settings:
    """Build a minimal checksum-bound source, profile, cleaning, and audit."""

    raw = tmp_path / "data/raw"
    processed = tmp_path / "data/processed"
    rejected = tmp_path / "data/rejected"
    quality = tmp_path / "reports/quality"
    charts = tmp_path / "reports/charts/profiling"
    for directory in (raw, processed, rejected, quality, charts, tmp_path / "docs"):
        directory.mkdir(parents=True)
    settings = Settings(tmp_path, raw, processed, rejected, tmp_path / "reports", tmp_path / "logs", 1_000_000)
    workbook = Workbook()
    workbook.active.append(EXPECTED_COLUMNS)
    workbook.active.append(("1", "A", "Item", 1, None, 1, None, "UK"))
    original = raw / "online_retail_II.xlsx"
    workbook.save(original)
    csv = raw / "online_retail_ii.csv"
    csv.write_text(",".join(EXPECTED_COLUMNS) + "\n1,A,Item,1,,1,,UK\n", encoding="utf-8")
    original_hash = sha256_file(original)
    csv_hash = sha256_file(csv)
    _json(quality / "dataset_metadata.json", {"conversion_status": "success", "original_filename": original.name, "generated_csv_filename": csv.name, "column_names": EXPECTED_COLUMNS, "original_file_size_bytes": original.stat().st_size, "original_sha256": original_hash, "generated_csv_file_size_bytes": csv.stat().st_size, "generated_csv_sha256": csv_hash, "combined_record_count": 1})
    _json(quality / "quality_profile.json", {"source_sha256": csv_hash, "row_count": 1, "column_names": EXPECTED_COLUMNS})
    (quality / "quality_profile.md").write_text("profile", encoding="utf-8")
    (tmp_path / "docs/DATA_QUALITY_ASSESSMENT.md").write_text("assessment", encoding="utf-8")
    for index in range(8):
        (charts / f"chart_{index}.png").write_bytes(b"chart")
    clean = processed / "cleaned_retail.csv"
    quarantine = rejected / "quarantined_retail.csv"
    clean.write_text("processed", encoding="utf-8")
    quarantine.write_text("rejected", encoding="utf-8")
    cleaning = {"source_sha256": csv_hash, "processed_sha256": sha256_file(clean), "rejected_sha256": sha256_file(quarantine), "duplicate_policy": "flag", "cleaning_configuration": {"duplicate_policy": "flag", "iqr_multiplier": 1.5}, "input_rows": 1, "retained_rows": 1, "removed_rows": 0, "quarantined_rows": 0, "cleaning_run_id": "a" * 32}
    _json(quality / "cleaning_operations.json", cleaning)
    _json(quality / "cleaning_summary.json", {**cleaning, "overall_audit_status": "passed", "audit_run_id": "b" * 32, "row_reconciliation": {"raw": 1, "retained": 1, "removed": 0, "quarantined": 0}, "financial_reconciliation": {"difference": "0.000"}})
    for name in OUTPUT_PATHS["audit"]:
        path = tmp_path / name
        if not path.exists():
            path.write_text("audit", encoding="utf-8")
    return settings


def test_valid_identity_graph(artifacts: Settings) -> None:
    """Source, profile, cleaning, and audit agree on file identities."""

    for key in ("acquisition", "profiling", "cleaning", "audit"):
        assert validate_stage(key, artifacts)


def test_modified_source_and_processed_files_are_rejected(artifacts: Settings) -> None:
    """A changed source or processed file cannot reuse prior reports."""

    raw = artifacts.raw_dir / "online_retail_ii.csv"
    raw.write_text("modified", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        validate_stage("acquisition", artifacts)
    raw.write_text(",".join(EXPECTED_COLUMNS) + "\n1,A,Item,1,,1,,UK\n", encoding="utf-8")
    (artifacts.processed_dir / "cleaned_retail.csv").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="stale"):
        validate_stage("cleaning", artifacts)


def test_stale_metadata_corrupt_json_and_missing_artifact(artifacts: Settings) -> None:
    """Reports are rejected when IDs, JSON, or required outputs drift."""

    quality = artifacts.reports_dir / "quality"
    summary = quality / "cleaning_summary.json"
    document = json.loads(summary.read_text(encoding="utf-8"))
    document["cleaning_run_id"] = "wrong"
    _json(summary, document)
    with pytest.raises(ValueError, match="stale"):
        validate_stage("audit", artifacts)
    summary.write_text("{invalid", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        validate_stage("audit", artifacts)
    (quality / "quality_profile.md").unlink()
    with pytest.raises(ValueError, match="incomplete"):
        validate_stage("profiling", artifacts)


def test_changed_cleaning_configuration_is_rejected(artifacts: Settings) -> None:
    """Changing the approved duplicate policy invalidates the cleaning stage."""

    path = artifacts.reports_dir / "quality/cleaning_operations.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["cleaning_configuration"]["duplicate_policy"] = "remove"
    _json(path, document)
    with pytest.raises(ValueError, match="stale"):
        validate_stage("cleaning", artifacts)


@pytest.fixture
def visual_artifacts(tmp_path: Path) -> tuple[Path, Path]:
    """Create a tiny but complete visualization manifest and files."""

    analysis_dir = tmp_path / "reports/analysis"
    chart_dir = tmp_path / "reports/charts"
    analysis_dir.mkdir(parents=True)
    chart_dir.mkdir(parents=True)
    summary = analysis_dir / "analysis_summary.json"
    _json(summary, {"database_run_id": "db", "processed_sha256": "processed", "analytical_csv_sha256": {}})
    charts = {}
    for name in ("monthly_sales_performance", "top_10_product_performance", "product_sales_concentration"):
        png = chart_dir / f"{name}.png"
        svg = chart_dir / f"{name}.svg"
        Image.new("RGB", (20, 10)).save(png, dpi=(300, 300))
        svg.write_text("<svg/>", encoding="utf-8")
        charts[name] = {"png": png.name, "svg": svg.name, "png_sha256": sha256_file(png), "svg_sha256": sha256_file(svg), "dimensions_px": [20, 10]}
    markdown = analysis_dir / "executive_findings.md"
    pdf = analysis_dir / "executive_findings.pdf"
    markdown.write_text("report", encoding="utf-8")
    pdf.write_bytes(b"/Type /Page\n")
    checks = {name: True for name in ("analysis_csv_checksums", "audited_database_identity", "monetary_totals", "monthly_order", "concentration_non_decreasing", "pdf_one_page_a4", "image_formats_and_resolution")}
    manifest = chart_dir / "visualization_manifest.json"
    _json(manifest, {"currency": "GBP", "analysis_run_id": sha256_file(summary), "database_loading_run_id": "db", "processed_sha256": "processed", "analytical_input_sha256": {}, "validation": checks, "charts": charts, "executive_reports": {"markdown": markdown.name, "markdown_sha256": sha256_file(markdown), "pdf": pdf.name, "pdf_info": {"sha256": sha256_file(pdf), "page_count": 1, "page_size_points": [595.44, 841.68]}}})
    return tmp_path, manifest


def test_visualization_manifest_rejects_tampering(visual_artifacts: tuple[Path, Path]) -> None:
    """Chart checksum, filename, and A4 metadata are checked before reuse."""

    from datarefine.pipeline_state import _visualization

    root, path = visual_artifacts
    assert _visualization(root)
    document = json.loads(path.read_text(encoding="utf-8"))
    _json(path, {**document, "currency": "invalid"})
    with pytest.raises(ValueError, match="stale"):
        _visualization(root)
    document["charts"]["monthly_sales_performance"]["png_sha256"] = "wrong"
    _json(path, document)
    with pytest.raises(ValueError, match="checksum"):
        _visualization(root)
    document["charts"]["monthly_sales_performance"]["png_sha256"] = sha256_file(root / "reports/charts/monthly_sales_performance.png")
    document["executive_reports"]["pdf_info"]["page_size_points"] = [100, 100]
    _json(path, document)
    with pytest.raises(ValueError, match="A4"):
        _visualization(root)
