"""Synthetic quality-profile checks without the public dataset."""

import csv
from pathlib import Path

import pytest
from PIL import Image

from datarefine.acquisition import sha256_file
from datarefine.config import Settings
from datarefine.profiling import ProfileError, profile_csv
from datarefine.profiling_charts import CHART_FILENAMES, generate_profiling_charts
from datarefine.profiling_extended import profile_dataset
from datarefine.quality_assessment import render_assessment
from datarefine.validation import EXPECTED_COLUMNS


@pytest.fixture
def profile_settings(tmp_path: Path) -> Settings:
    """Provide an isolated raw directory for small CSV fixtures."""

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


def write_csv(path: Path, rows: list[list[str]]) -> None:
    """Write a small, correctly quoted transaction CSV."""

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(EXPECTED_COLUMNS)
        writer.writerows(rows)


def test_profile_counts_quality_signals(profile_settings: Settings) -> None:
    """Check blanks, repeated rows, dates, and transaction anomalies."""

    path = profile_settings.raw_dir / "sample.csv"
    repeated = ["C001", "A", "Item", "-2", "2009-12-01 08:00:00", "0", "", "UK"]
    write_csv(
        path,
        [
            repeated,
            repeated,
            ["2", "B", "", "0", "2010-01-02 09:00:00", "1.5", "42", "US"],
            ["3", "B", "NA", "bad", "not-a-date", "-1", "43", "US"],
        ],
    )
    before = sha256_file(path)

    result = profile_csv(
        profile_settings, path, expected_sha256=before, expected_rows=4
    )

    assert result["row_count"] == 4
    assert result["duplicate_rows_after_first"] == 1
    assert result["rows_with_any_blank"] == 3
    assert result["blank_cells_per_column"]["Customer ID"] == 2
    assert result["blank_cells_per_column"]["Description"] == 1
    assert result["distinct_nonblank_values_per_column"]["Description"] == 2
    assert result["invoice_c_prefix_rows"] == 2
    assert result["quantity"]["negative_count"] == 2
    assert result["quantity"]["zero_count"] == 1
    assert result["quantity"]["invalid_nonblank_count"] == 1
    assert result["price"]["negative_count"] == 1
    assert result["price"]["zero_count"] == 2
    assert result["invoice_date"]["invalid_nonblank_count"] == 1
    assert result["invoice_date"]["earliest"] == "2009-12-01T08:00:00"
    assert result["invoice_date"]["latest"] == "2010-01-02T09:00:00"
    assert sha256_file(path) == before
    assert not list(profile_settings.raw_dir.glob(".profile-*"))


def test_profile_rejects_unverified_source(profile_settings: Settings) -> None:
    """Do not profile a CSV that differs from acquisition metadata."""

    path = profile_settings.raw_dir / "sample.csv"
    write_csv(path, [["1", "A", "Item", "1", "2009-12-01", "1", "", "UK"]])

    with pytest.raises(ProfileError, match="checksum"):
        profile_csv(profile_settings, path, expected_sha256="0" * 64)
    with pytest.raises(ProfileError, match="row count"):
        profile_csv(profile_settings, path, expected_rows=2)


def test_extended_profile_and_charts(profile_settings: Settings) -> None:
    """Reconcile business signals and render all eight aggregate charts."""

    path = profile_settings.raw_dir / "sample.csv"
    write_csv(
        path,
        [
            ["C1", "12345", "Widget", "-2", "2009-12-01 08:00:00", "0", "1", "UK"],
            ["C1", "12345", " Widget ", "1", "2009-12-01 09:00:00", "0", "2", "Uk"],
            ["2", "POST", "", "100", "2010-01-02 10:00:00", "-1", "", "UK"],
            ["2", "POST", "Widget  Big", "1", "2010-01-02 11:00:00", "1", "3", "UK"],
            ["3", "12345", "Widget", "1", "2010-01-02 11:00:00", "1", "3", "UK"],
        ],
    )
    before = sha256_file(path)
    result = profile_dataset(profile_settings, path, expected_sha256=before, expected_rows=5)
    extended = result["extended"]
    business = extended["business_integrity"]

    assert extended["row_count_check"] == 5
    assert extended["observed_csv_read_dtypes"]["Customer ID"] == "string"
    assert extended["blank_percent_of_rows_per_column"]["Customer ID"] == 20.0
    assert extended["rows_with_multiple_blank_fields"] == 1
    assert extended["text_quality"]["leading_or_trailing_whitespace_rows_by_column"]["Description"] == 1
    assert extended["text_quality"]["repeated_internal_whitespace_rows_by_column"]["Description"] == 1
    assert extended["text_quality"]["capitalization_variant_groups"]["Country"] == 1
    assert extended["text_quality"]["blank_description_rows_with_single_observed_stock_description"] == 1
    assert business["unique_invoices"] == 3
    assert business["unique_stock_codes"] == 2
    assert business["unique_identifiable_customers"] == 3
    assert business["invoices_with_multiple_nonblank_customers"] == 1
    assert business["invoices_with_multiple_countries"] == 1
    assert business["repeated_invoice_stock_pairs"] == 2
    assert business["nonstandard_stock_code_rows"] == 2
    assert business["cancellation_negative_quantity_overlap"]["c_prefix_and_negative_quantity"] == 1
    assert extended["numeric_descriptive"]["Quantity"]["iqr_outlier_count"] == 2
    assert sum(extended["date_analysis"]["monthly_row_counts"].values()) == 5

    assessment = render_assessment(result)
    assert "**Denominator for every affected-record percentage:** 5 transaction rows" in assessment
    assert "## DQ-01" in assessment
    assert "C1" not in assessment

    charts = generate_profiling_charts(result, profile_settings.reports_dir / "charts")
    assert {chart.name for chart in charts} == set(CHART_FILENAMES)
    for chart in charts:
        with Image.open(chart) as image:
            image.verify()
    assert sha256_file(path) == before
    assert not list(profile_settings.raw_dir.glob(".profile-*"))
    assert not list(profile_settings.raw_dir.glob(".profile-pairs-*"))
