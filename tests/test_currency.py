"""Currency belongs to the presentation contract, never numeric storage."""

import csv
import json
from decimal import Decimal

import pytest

from datarefine.analysis.reporting import _cell, render_findings
from datarefine.analysis.visualization import MONEY_COLUMNS
from datarefine.config import PROJECT_ROOT
from datarefine.currency import CURRENCY, CURRENCY_NOTE, sterling
from datarefine.gui.clean_views import clean_snapshot
from datarefine.gui.profile_views import profile_snapshot


@pytest.mark.parametrize(
    ("raw", "label"),
    [
        ("987654321012345.678", "£987,654,321,012,345.678"),
        ("-0.005", "-£0.005"),
        ("0", "£0.000"),
        ("42.12371", "£42.124"),
    ],
)
def test_sterling_display(raw: str, label: str) -> None:
    """Keep exact numeric cells independent of formatted text."""
    value = Decimal(raw)
    assert sterling(value) == label
    assert _cell(value) == raw


def test_currency_contract() -> None:
    """Check the manifest, rendered reports and chart units together."""
    reports = PROJECT_ROOT / "reports"
    manifest = json.loads((reports / "charts/visualization_manifest.json").read_bytes())
    assert CURRENCY == manifest["currency"] == "GBP"
    assert manifest["currency_note"] == CURRENCY_NOTE
    analysis = json.loads((reports / "analysis/analysis_summary.json").read_bytes())
    findings = render_findings(analysis)
    assert findings == (reports / "analysis/sql_findings.md").read_text(
        encoding="utf-8"
    )
    assert sterling(analysis["overall_average_order_value"]) in findings
    for name in [
        "analysis/executive_findings.md",
        "analysis/sql_findings.md",
        "quality/database_load_report.md",
        "quality/data_quality_report.md",
        "quality/quality_profile.md",
    ]:
        assert CURRENCY_NOTE in (reports / name).read_text(encoding="utf-8")
    for chart in manifest["charts"].values():
        assert CURRENCY in (reports / "charts" / chart["svg"]).read_text(
            encoding="utf-8"
        )
    for name in analysis["analytical_csv_sha256"]:
        with (reports / "analysis" / name).open(encoding="utf-8-sig", newline="") as f:
            rows = csv.DictReader(f)
            fields = MONEY_COLUMNS.intersection(rows.fieldnames or [])
            for row in rows:
                for field in fields:
                    if row[field]:
                        assert Decimal(row[field]).is_finite()
    quantity, price = profile_snapshot(PROJECT_ROOT)["sections"][3]
    assert not quantity["sterling"] and price["sterling"]
    signed = analysis["financial_bridge"]["total_signed_transaction_amount"]
    assert clean_snapshot(PROJECT_ROOT)["sections"][9]["cards"][0][1] == signed
