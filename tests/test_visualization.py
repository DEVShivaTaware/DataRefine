"""Synthetic input, rendering, privacy, and publication checks for Phase 6."""

import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from PIL import Image

from datarefine.analysis.executive import executive_facts, render_markdown, render_pdf
from datarefine.analysis.query_runner import OUTPUTS, QUERIES, SCHEMAS
from datarefine.analysis.visualization import (
    ValidatedAnalysis,
    VisualizationError,
    _validate_table,
    assert_output_directory,
    concentration_chart,
    concentration_facts,
    load_validated_analysis,
    monthly_chart,
    monthly_facts,
    product_chart,
    sha256_file,
    top_products,
)
from scripts import generate_visualizations as command


def _monthly() -> pd.DataFrame:
    return pd.DataFrame({
        "month_start": ["2020-01-01", "2020-02-01", "2020-03-01"],
        "is_partial_month": ["True", "False", "True"],
        "gross_candidate_sales": ["20.000", "30.000", "15.000"],
        "cancellation_value": ["5.000", "10.000", "0.000"],
        "net_candidate_sales": ["15.000", "20.000", "15.000"],
    })


def _products() -> pd.DataFrame:
    rows = [
        {"stock_code": "P2", "reference_description": "", "gross_candidate_sales": "20.000", "cancellation_value": "20.000", "net_candidate_sales": "0.000"},
        {"stock_code": "P1", "reference_description": "Reliable description", "gross_candidate_sales": "20.000", "cancellation_value": "25.000", "net_candidate_sales": "-5.000"},
    ]
    rows.extend({"stock_code": f"P{index}", "reference_description": "", "gross_candidate_sales": f"{20-index}.000", "cancellation_value": "0", "net_candidate_sales": f"{20-index}.000"} for index in range(3, 12))
    return pd.DataFrame(rows)


def _concentration() -> pd.DataFrame:
    return pd.DataFrame({
        "stock_code": ["P1", "P2", "P3", "P4"],
        "product_sales_rank": ["1", "2", "3", "4"],
        "gross_candidate_sales": ["40.000", "30.000", "20.000", "10.000"],
        "cumulative_sales_amount": ["40.000", "70.000", "90.000", "100.000"],
        "cumulative_sales_contribution_pct": ["40", "70", "90", "100"],
        "products_to_50_pct": ["2"] * 4,
        "products_to_80_pct": ["3"] * 4,
        "products_to_90_pct": ["3"] * 4,
    })


def test_monthly_order_partial_and_exact_values() -> None:
    frame = _monthly()
    assert monthly_facts(frame) == {"best_complete_month": "2020-02-01", "best_complete_gross": "30.000"}
    for index, value in ((1, "2020-01-01"), (0, "2020-02-01")):
        broken = frame.copy()
        broken.loc[index, "month_start"] = value
        with pytest.raises(VisualizationError):
            monthly_facts(broken)
    broken = frame.copy()
    broken.loc[0, "is_partial_month"] = "False"
    with pytest.raises(VisualizationError, match="Partial-month"):
        monthly_facts(broken)
    broken = frame.copy()
    broken.loc[1, "gross_candidate_sales"] = "30.001"
    with pytest.raises(VisualizationError, match="reconcile"):
        monthly_facts(broken)


def test_top_products_ties_negative_net_and_missing_description() -> None:
    selected = top_products(_products())
    assert len(selected) == 10
    assert selected["stock_code"].tolist()[:2] == ["P1", "P2"]
    assert selected.iloc[0]["net_candidate_sales"] == "-5.000"
    assert selected.iloc[1]["net_candidate_sales"] == "0.000"
    assert selected.iloc[1]["reference_description"] == ""


def test_concentration_thresholds_and_invalid_cumulative() -> None:
    frame = _concentration()
    facts = concentration_facts(frame)
    assert facts["thresholds"]["50"]["products"] == 2
    assert facts["thresholds"]["80"]["products"] == 3
    assert facts["thresholds"]["80"]["product_pct"] == "75"
    broken = frame.copy()
    broken.loc[2, "cumulative_sales_amount"] = "89.000"
    with pytest.raises(VisualizationError, match="Cumulative"):
        concentration_facts(broken)
    broken = frame.copy()
    broken.loc[3, "cumulative_sales_contribution_pct"] = "99"
    with pytest.raises(VisualizationError, match="contribution"):
        concentration_facts(broken)


def test_missing_stale_schema_and_monetary_input(tmp_path: Path) -> None:
    reports = tmp_path / "reports/analysis"
    reports.mkdir(parents=True)
    with pytest.raises(VisualizationError, match="summary is missing"):
        load_validated_analysis(tmp_path, verify_database=False)
    summary = {"validation_status": "passed", "analytical_csv_sha256": {name: "0" * 64 for name in OUTPUTS.values()}}
    summary_path = reports / "analysis_summary.json"
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    with pytest.raises(VisualizationError, match="CSV is missing"):
        load_validated_analysis(tmp_path, verify_database=False)
    first = reports / OUTPUTS[QUERIES[0]]
    first.write_text("bad", encoding="utf-8")
    with pytest.raises(VisualizationError, match="checksum is stale"):
        load_validated_analysis(tmp_path, verify_database=False)
    summary["analytical_csv_sha256"][first.name] = sha256_file(first)
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    with pytest.raises(VisualizationError, match="schema"):
        load_validated_analysis(tmp_path, verify_database=False)
    values = {column: "" for column in SCHEMAS[QUERIES[0]]}
    values["gross_candidate_sales"] = "NaN"
    with pytest.raises(VisualizationError, match="not finite"):
        _validate_table(QUERIES[0], pd.DataFrame([values]))


def test_chart_formats_dpi_and_repeatability(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    monthly_a = monthly_chart(_monthly(), first)
    monthly_b = monthly_chart(_monthly(), second)
    assert monthly_a["png_sha256"] == monthly_b["png_sha256"]
    assert monthly_a["svg_sha256"] == monthly_b["svg_sha256"]
    product = product_chart(_products(), first)
    concentration = concentration_chart(_concentration(), first)
    for chart in (monthly_a, product, concentration):
        assert chart["png_dpi"] == [300, 300]
        with Image.open(first / chart["png"]) as image:
            image.verify()
        assert (first / chart["svg"]).read_text(encoding="utf-8").startswith("<?xml")


def test_executive_reports_one_page_and_no_customer_key(tmp_path: Path) -> None:
    quality = tmp_path / "reports/quality"
    quality.mkdir(parents=True)
    (quality / "cleaning_summary.json").write_text(json.dumps({
        "row_reconciliation": {"retained": 6, "removed": 0, "quarantined": 0},
        "missing_values": {"missing_customer_after": 1},
    }), encoding="utf-8")
    summary = {
        "database_rows": 6, "eligible_identifiable_customers": 2,
        "financial_bridge": {"gross_candidate_sales": "45", "cancellation_value": "10",
                             "net_candidate_sales": "35", "total_signed_transaction_amount": "35",
                             "without_flagged_duplicates_net": "30", "flagged_duplicate_lines": 1},
        "best_complete_month": {"month_start": "2020-02-01", "gross_candidate_sales": "30"},
    }
    tables = {
        QUERIES[1]: pd.DataFrame([{"country": "UK", "gross_candidate_sales": "35"}, {"country": "FR", "gross_candidate_sales": "10"}]),
        QUERIES[2]: pd.DataFrame([{"stock_code": "P1", "reference_description": "", "gross_candidate_sales": "30", "cancellation_value": "10", "net_candidate_sales": "20"}, {"stock_code": "P2", "reference_description": "", "gross_candidate_sales": "15", "cancellation_value": "0", "net_candidate_sales": "15"}]),
        QUERIES[3]: pd.DataFrame([{"contribution_band": "top_1_pct", "customer_count": "1", "customer_gross_contribution_pct": "75"}]),
        QUERIES[6]: pd.DataFrame([{"segment": "At-risk customers", "customer_count": "1"}]),
        QUERIES[7]: pd.DataFrame([{"products_to_80_pct": "2"}, {"products_to_80_pct": "2"}]),
    }
    facts = executive_facts(ValidatedAnalysis(summary, tables, "a" * 64, {}), tmp_path)
    assert "77.78%" in facts["findings"][0]
    assert "100.00%" in facts["findings"][1]
    assert "5.000" in facts["sensitivity"]
    markdown = tmp_path / "executive_findings.md"
    pdf = tmp_path / "executive_findings.pdf"
    preview = tmp_path / "preview.png"
    render_markdown(facts, markdown)
    info = render_pdf(facts, pdf, preview)
    assert info["page_count"] == 1
    assert abs(info["page_size_points"][0] - 595.44) < 1
    assert abs(info["page_size_points"][1] - 841.68) < 1
    assert "customer_key" not in markdown.read_text(encoding="utf-8")
    with Image.open(preview) as image:
        image.verify()


def test_output_path_guard_and_sanitized_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert_output_directory(tmp_path, tmp_path / "reports/charts", "charts")
    with pytest.raises(VisualizationError, match="not approved"):
        assert_output_directory(tmp_path, tmp_path / "outside", "charts")
    monkeypatch.setattr(command, "load_settings", lambda: SimpleNamespace(project_root=tmp_path))
    monkeypatch.setattr(command, "generate", lambda _root: (_ for _ in ()).throw(VisualizationError("secret-example")))
    assert command.main() == 2
    assert "secret-example" not in capsys.readouterr().err
