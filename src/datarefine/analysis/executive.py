"""Create concise executive Markdown and one-page A4 PDF from one fact set."""

import json
import re
import textwrap
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from datarefine.analysis.query_runner import QUERIES
from datarefine.analysis.visualization import (
    BLUE,
    GRID,
    MUTED,
    NAVY,
    PAPER,
    RED,
    TEAL,
    ValidatedAnalysis,
    VisualizationError,
    exact,
    sha256_file,
    top_products,
)
from datarefine.currency import CURRENCY_NOTE
from datarefine.currency import sterling as _amount


def executive_facts(analysis: ValidatedAnalysis, root: Path) -> dict[str, Any]:
    """Calculate all public findings from validated SQL outputs and audit data."""

    summary = analysis.summary
    bridge = summary["financial_bridge"]
    quality = json.loads((root / "reports/quality/cleaning_summary.json").read_text(encoding="utf-8"))
    country = analysis.tables[QUERIES[1]]
    products = top_products(analysis.tables[QUERIES[2]])
    bands = analysis.tables[QUERIES[3]]
    rfm = analysis.tables[QUERIES[6]]
    concentration = analysis.tables[QUERIES[7]]
    gross = exact(bridge["gross_candidate_sales"])
    top_country = country.iloc[0]
    country_pct = exact(top_country["gross_candidate_sales"]) * 100 / gross
    top_band = bands.loc[bands["contribution_band"] == "top_1_pct"].iloc[0]
    top_band_pct = exact(top_band["customer_gross_contribution_pct"])
    at_risk = int(rfm.loc[rfm["segment"] == "At-risk customers", "customer_count"].iloc[0])
    eligible = int(summary["eligible_identifiable_customers"])
    at_risk_pct = Decimal(at_risk) * 100 / eligible
    product_count = len(concentration)
    to_80 = int(concentration["products_to_80_pct"].iloc[0])
    to_80_pct = Decimal(to_80) * 100 / product_count
    product_rows = products.to_dict("records")
    largest_gap = max(
        product_rows,
        key=lambda row: (exact(row["gross_candidate_sales"]) - exact(row["net_candidate_sales"]), row["stock_code"]),
    )
    duplicate_net_delta = exact(bridge["net_candidate_sales"]) - exact(bridge["without_flagged_duplicates_net"])
    return {
        "title": "DataRefine | Executive findings",
        "subtitle": "UCI Online Retail II | audited ETL and read-only SQL analysis",
        "gross": _amount(gross), "cancellation": _amount(bridge["cancellation_value"]),
        "net": _amount(bridge["net_candidate_sales"]),
        "signed": _amount(bridge["total_signed_transaction_amount"]),
        "records": int(summary["database_rows"]),
        "retained": int(quality["row_reconciliation"]["retained"]),
        "removed": int(quality["row_reconciliation"]["removed"]),
        "quarantined": int(quality["row_reconciliation"]["quarantined"]),
        "duplicate_lines": int(bridge["flagged_duplicate_lines"]),
        "missing_customer_lines": int(quality["missing_values"]["missing_customer_after"]),
        "findings": [
            f"Geographic concentration: {top_country['country']} contributed {country_pct:.2f}% of gross candidate sales ({_amount(top_country['gross_candidate_sales'])}).",
            f"Product concentration: {to_80:,} of {product_count:,} qualifying products ({to_80_pct:.2f}%) reached 80% of gross candidate sales. The observed share does not establish an 80/20 rule.",
            f"Customer mix: the top {int(top_band['customer_count']):,} ranked identifiable customers contributed {top_band_pct:.2f}% of identifiable-customer gross; {at_risk:,} of {eligible:,} identifiable purchasers ({at_risk_pct:.2f}%) were in the descriptive at-risk RFM segment.",
            f"Time pattern: {summary['best_complete_month']['month_start'][:7]} was the highest complete month by gross candidate sales ({_amount(summary['best_complete_month']['gross_candidate_sales'])}). First and last months are partial.",
            f"Gross versus net: stock code {largest_gap['stock_code']} had {_amount(largest_gap['gross_candidate_sales'])} gross candidate sales and {_amount(largest_gap['net_candidate_sales'])} net candidate sales. Cancellation candidates are not matched to purchases.",
        ],
        "sensitivity": f"Excluding {int(bridge['flagged_duplicate_lines']):,} flagged exact repeats would lower candidate net by {_amount(duplicate_net_delta)}, from {_amount(bridge['net_candidate_sales'])} to {_amount(bridge['without_flagged_duplicates_net'])}. Repeated records may be legitimate.",
        "implication": "The geography and portfolio concentration point to focused operational review; the RFM group suggests a cohort to investigate. These historical associations do not establish causation or forecast future behavior.",
        "limits": "Tax, fulfillment and matched returns are unknown. Missing customer IDs and partial edge months limit interpretation; outliers remain included.",
    }


def render_markdown(facts: dict[str, Any], path: Path) -> None:
    """Write the portfolio-ready one-page narrative from shared facts."""

    lines = [
        f"# {facts['title']}", "",
        f"*{facts['subtitle']}*", "",
        "## Objective and dataset", "",
        f"DataRefine turns the UCI Online Retail II workbook into an audited PostgreSQL dataset for reproducible exploratory analysis. All {facts['records']:,} records were retained; {facts['removed']:,} were removed and {facts['quarantined']:,} quarantined. It flagged {facts['duplicate_lines']:,} exact repeats and retained {facts['missing_customer_lines']:,} lines without customer IDs.", "",
        "## Candidate metrics", "", CURRENCY_NOTE, "",
        f"**Gross:** {facts['gross']} | **Cancellation value:** {facts['cancellation']} | **Net:** {facts['net']}. The full signed amount across all classifications was {facts['signed']}.", "",
        "## Five observed findings", "",
        *[f"{index}. {finding}" for index, finding in enumerate(facts["findings"], 1)], "",
        "## Implications and sensitivity", "",
        facts["implication"], "",
        facts["sensitivity"], "",
        "## Limits", "",
        facts["limits"], "",
        "## Charts", "",
        "[Monthly performance](../charts/monthly_sales_performance.png) · [Top 10 products](../charts/top_10_product_performance.png) · [Product concentration](../charts/product_sales_concentration.png)", "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def _pdf_block(fig: plt.Figure, title: str, body: str, y: float) -> float:
    """Draw one section and return the next top coordinate."""

    fig.text(0.075, y, title, color=NAVY, fontsize=10.3, fontweight="bold", va="top")
    lines = textwrap.wrap(body, width=98, break_long_words=False, break_on_hyphens=False)
    fig.text(0.075, y - 0.025, "\n".join(lines), color=NAVY, fontsize=8.2, va="top", linespacing=1.33)
    return y - 0.025 - len(lines) * 0.016 - 0.013


def render_pdf(facts: dict[str, Any], path: Path, preview_path: Path) -> dict[str, Any]:
    """Create and structurally verify a single A4 page using installed Matplotlib."""

    fig = plt.figure(figsize=(8.27, 11.69), facecolor=PAPER)
    try:
        banner = FancyBboxPatch((0, 0.89), 1, 0.11, transform=fig.transFigure,
                                boxstyle="square,pad=0", facecolor=NAVY, edgecolor=NAVY)
        fig.patches.append(banner)
        fig.text(0.075, 0.958, "DATAREFINE", fontsize=20, color=PAPER, fontweight="bold", va="top")
        fig.text(0.075, 0.920, "Executive findings | UCI Online Retail II", fontsize=9, color="#D6E6F1", va="top")
        for index, (label, value, color) in enumerate((
            ("GROSS CANDIDATE", facts["gross"], BLUE),
            ("CANCELLATION", facts["cancellation"], RED),
            ("NET CANDIDATE", facts["net"], TEAL),
        )):
            x = 0.075 + index * 0.305
            card = FancyBboxPatch((x, 0.807), 0.275, 0.065, transform=fig.transFigure,
                                  boxstyle="round,pad=0.006,rounding_size=0.008",
                                  facecolor="#F5F8FA", edgecolor=GRID)
            fig.patches.append(card)
            fig.text(x + 0.012, 0.85, label, fontsize=7.2, color=MUTED, va="top", fontweight="bold")
            fig.text(x + 0.012, 0.826, value, fontsize=11.0, color=color, va="top", fontweight="bold")
        fig.text(0.075, 0.785, "\n".join(textwrap.wrap(CURRENCY_NOTE, 117)), fontsize=7.6, color=MUTED, va="top")
        y = 0.737
        y = _pdf_block(fig, "Objective & data quality", f"Audited ETL retained all {facts['records']:,} transaction lines with no removals or quarantine. Full signed amount {facts['signed']}. It flagged {facts['duplicate_lines']:,} exact repeats and retained {facts['missing_customer_lines']:,} lines without customer IDs.", y)
        y = _pdf_block(fig, "Five observed findings", facts["findings"][0], y)
        for finding in facts["findings"][1:]:
            y = _pdf_block(fig, "", finding, y + 0.016)
        y = _pdf_block(fig, "Implications", facts["implication"], y)
        y = _pdf_block(fig, "Duplicate-policy sensitivity", facts["sensitivity"], y)
        y = _pdf_block(fig, "Limits", facts["limits"], y)
        if y < 0.080:
            raise VisualizationError("Executive report exceeds one page")
        fig.text(0.075, 0.055, "CHARTS  Monthly performance  |  Top 10 products  |  Product concentration", fontsize=7.6, color=MUTED)
        fig.text(0.925, 0.055, "1 / 1", fontsize=7.6, color=MUTED, ha="right")
        fig.savefig(path, format="pdf", metadata={"Title": facts["title"], "Creator": "DataRefine", "CreationDate": None, "ModDate": None})
        fig.savefig(preview_path, dpi=150, facecolor=PAPER)
    finally:
        plt.close(fig)
    raw = path.read_bytes()
    if not raw.startswith(b"%PDF-") or len(re.findall(rb"/Type\s*/Page\b", raw)) != 1:
        raise VisualizationError("Executive PDF does not contain exactly one page")
    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", raw)
    if box is None or abs(float(box[1]) - 595.44) > 1 or abs(float(box[2]) - 841.68) > 1:
        raise VisualizationError("Executive PDF page is not A4")
    return {"page_count": 1, "page_size_points": [float(box[1]), float(box[2])], "sha256": sha256_file(path)}


def create_executive_reports(analysis: ValidatedAnalysis, root: Path, directory: Path) -> dict[str, Any]:
    """Render Markdown and PDF from one validated fact set."""

    started = time.perf_counter()
    facts = executive_facts(analysis, root)
    markdown = directory / "executive_findings.md"
    pdf = directory / "executive_findings.pdf"
    preview = directory / "executive_preview.png"
    render_markdown(facts, markdown)
    pdf_info = render_pdf(facts, pdf, preview)
    return {
        "description": "One-page executive narrative from validated SQL aggregates",
        "markdown": markdown.name, "markdown_sha256": sha256_file(markdown),
        "pdf": pdf.name, "pdf_info": pdf_info,
        "preview": preview.name,
        "duration_seconds": round(time.perf_counter() - started, 3),
    }
