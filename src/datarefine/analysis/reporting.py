"""Publish aggregate analytics with spreadsheet-safe CSV text fields."""

import csv
import hashlib
import json
import os
import shutil
import tempfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from datarefine.analysis.query_runner import OUTPUTS, QUERIES, AnalysisError
from datarefine.currency import CURRENCY_NOTE
from datarefine.currency import sterling as _money


def _cell(value: object) -> object:
    """Protect spreadsheet text from formula execution."""

    if value is None:
        return ""
    if isinstance(value, (date, datetime, Decimal)):
        return str(value)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value





def _best_complete_month(rows: list[dict]) -> dict | None:
    complete = [row for row in rows if not row["is_partial_month"]]
    return max(complete, key=lambda row: (row["gross_candidate_sales"], -row["month_start"].toordinal())) if complete else None


def _render_analysis(directory: Path, execution: dict) -> dict:
    """Render all outputs inside a private staging directory."""

    for name in QUERIES:
        rows = execution["results"][name]
        path = directory / OUTPUTS[name]
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows({key: _cell(value) for key, value in row.items()} for row in rows)
    input_checksums = {}
    for filename in OUTPUTS.values():
        with (directory / filename).open("rb") as stream:
            input_checksums[filename] = hashlib.file_digest(stream, "sha256").hexdigest()
    monthly, country, product, customer, growth, cancellation, rfm, concentration = (
        execution["results"][name] for name in QUERIES
    )
    best = _best_complete_month(monthly)
    top_countries = country[:5]
    top_products = product[:5]
    comparable_growth = [row for row in growth if row["gross_growth_status"] == "comparable"]
    strongest_growth = max(comparable_growth, key=lambda row: row["gross_growth_pct"]) if comparable_growth else None
    weakest_growth = min(comparable_growth, key=lambda row: row["gross_growth_pct"]) if comparable_growth else None
    top_cancellations = cancellation[:5]
    thresholds = {key: concentration[0][key] for key in ("products_to_50_pct", "products_to_80_pct", "products_to_90_pct")}
    summary = {
        "database_run_id": execution["database_run_id"],
        "audit_run_id": execution["audit_run_id"],
        "processed_sha256": execution["processed_sha256"],
        "schema_version": execution["schema_version"],
        "database_rows": execution["database_rows"],
        "analytical_csv_sha256": input_checksums,
        "validation_status": execution["validation_status"],
        "financial_bridge": execution["bridge"],
        "overall_purchase_invoices": execution["overall_purchase_invoices"],
        "overall_average_order_value": execution["overall_average_order_value"],
        "financial_bridge_by_classification": execution["bridge_by_type"],
        "eligible_identifiable_customers": execution["eligible_customer_count"],
        "identifiable_customer_gross": execution["identifiable_customer_gross"],
        "best_complete_month": best,
        "top_five_countries": top_countries,
        "top_five_products": top_products,
        "customer_contribution_bands": customer,
        "strongest_comparable_monthly_growth": strongest_growth,
        "weakest_comparable_monthly_growth": weakest_growth,
        "top_five_product_cancellation_ratios": top_cancellations,
        "minimum_sales_units_for_cancellation_ratio": execution["min_sales_units"],
        "rfm_segments": rfm,
        "product_concentration_thresholds": thresholds,
        "products_with_qualifying_sales": len(concentration),
        "query_durations_seconds": execution["durations_seconds"],
        "explain_analyze": execution["explain"],
        "outputs": list(OUTPUTS.values()) + ["analysis_summary.json", "sql_findings.md"],
    }
    (directory / "analysis_summary.json").write_text(
        json.dumps(summary, indent=2, default=str, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (directory / "sql_findings.md").write_text(render_findings(summary), encoding="utf-8")
    return summary


def render_findings(summary: dict) -> str:
    """Render validated aggregate results without querying or rewriting CSVs."""
    bridge = summary["financial_bridge"]
    best = summary["best_complete_month"]
    top_countries = summary["top_five_countries"]
    top_products = summary["top_five_products"]
    customer = summary["customer_contribution_bands"]
    strongest_growth = summary["strongest_comparable_monthly_growth"]
    weakest_growth = summary["weakest_comparable_monthly_growth"]
    top_cancellations = summary["top_five_product_cancellation_ratios"]
    rfm = summary["rfm_segments"]
    thresholds = summary["product_concentration_thresholds"]
    lines = [
        "# DataRefine SQL Findings", "",
        "## Executive summary", "",
        f"Gross candidate sales were {_money(bridge['gross_candidate_sales'])}; observed cancellation value was {_money(bridge['cancellation_value'])}; net candidate sales were {_money(bridge['net_candidate_sales'])}. Across {summary['overall_purchase_invoices']:,} qualifying invoices, average order value was {_money(summary['overall_average_order_value'])}. These are candidate operational measures, not audited revenue.", "",
        "## Analytical scope and metric definitions", "",
        f"All {summary['database_rows']:,} loaded lines remain in the signed bridge. Sale candidates with positive amounts form gross candidate sales. Negative cancellation candidates form cancellation value. Exact repeats remain under the `flag` policy. {CURRENCY_NOTE} See `docs/BUSINESS_METRICS.md` for denominators and exclusions.", "",
        "## Monthly sales performance", "",
        f"Highest complete month by gross candidate sales: {best['month_start'] if best else 'none'} ({_money(best['gross_candidate_sales']) if best else 'undefined'}). First and last observation months are flagged partial.", "",
        "## Country performance", "",
        *[f"- {row['country']}: {_money(row['gross_candidate_sales'])} gross candidate sales ({Decimal(str(row['gross_contribution_pct'])):.2f}% of total)." for row in top_countries], "",
        "## Product performance", "",
        *[f"- {row['stock_code']}: {_money(row['gross_candidate_sales'])} gross candidate sales; {row['units_sold']:,} units." for row in top_products], "",
        "## Customer contribution", "",
        *[f"- {row['contribution_band']}: {row['customer_count']:,} customers, {Decimal(str(row['customer_gross_contribution_pct'])):.2f}% of identifiable-customer gross." for row in customer], "",
        "## Month-over-month growth", "",
        f"Strongest comparable gross growth: {strongest_growth['month_start'] if strongest_growth else 'none'} ({Decimal(str(strongest_growth['gross_growth_pct'])):.2f}% if applicable)." if strongest_growth else "No comparable complete-month growth is available.",
        f"Weakest comparable gross growth: {weakest_growth['month_start']} ({Decimal(str(weakest_growth['gross_growth_pct'])):.2f}%)." if weakest_growth else "", "",
        "## Product cancellation analysis", "",
        f"The ratio uses a minimum of {summary['minimum_sales_units_for_cancellation_ratio']} qualifying sold units. It compares observed cancellation-candidate units with sold units and is not a matched-return probability. Top observed ratios:",
        *[f"- {row['stock_code']}: {Decimal(str(row['cancellation_to_sales_unit_pct'])):.2f}% ({row['cancellation_candidate_units']:,} candidate cancelled units / {row['qualifying_units_sold']:,} sold units)." for row in top_cancellations], "",
        "## RFM customer segmentation", "",
        *[f"- {row['segment']}: {row['customer_count']:,} identifiable purchasing customers." for row in rfm], "",
        "## Product sales concentration", "",
        f"Among {summary['products_with_qualifying_sales']:,} products with qualifying sales, the first {thresholds['products_to_50_pct']:,}, {thresholds['products_to_80_pct']:,}, and {thresholds['products_to_90_pct']:,} products reached 50%, 80%, and 90% of gross candidate sales, respectively.", "",
        "## Duplicate-policy sensitivity", "",
        f"Removing {bridge['flagged_duplicate_lines']:,} flagged exact repeated lines would change gross candidate sales from {_money(bridge['gross_candidate_sales'])} to {_money(bridge['without_flagged_duplicates_gross'])}, cancellation value from {_money(bridge['cancellation_value'])} to {_money(bridge['without_flagged_duplicates_cancellation'])}, and net candidate sales from {_money(bridge['net_candidate_sales'])} to {_money(bridge['without_flagged_duplicates_net'])}. Repeated rows may be legitimate.", "",
        "## Financial bridge and data quality limitations", "",
        f"Gross minus cancellation plus other signed classifications equals the complete signed transaction amount: {_money(bridge['gross_candidate_sales'])} − {_money(bridge['cancellation_value'])} + {_money(bridge['other_signed_amount'])} = {_money(bridge['total_signed_transaction_amount'])}. Other classifications include ambiguous events, negative-price adjustments, and zero-price events. Missing customer IDs are excluded only from customer measures. Outliers remain included. Cancellations are not matched to original sales; first and last months are partial. Product descriptions can be uncertain.", "",
        *[f"- {row['transaction_type']}: {row['line_count']:,} lines; signed amount {_money(row['signed_amount'])}." for row in summary["financial_bridge_by_classification"]], "",
        "## Query performance", "",
        *[f"- {name}: {seconds:.3f} seconds." for name, seconds in summary["query_durations_seconds"].items()], "",
        *[f"- EXPLAIN {name}: {plan['execution_ms']:.1f} ms execution; operators include {', '.join(dict.fromkeys(node['node_type'] for node in plan['nodes']))}." for name, plan in summary["explain_analyze"].items()], "",
        "Monthly aggregation scanned the full transaction population and hashed invoices; the planner also used index-only scans to locate date bounds. Product aggregation used index scans and a merge join. Estimated versus actual row counts for each operator are in `analysis_summary.json`. Full-population sequential scans can be appropriate; no index or configuration change was made.", "",
        "## Business implications", "",
        "The concentration, geographic, and monthly measures identify where to investigate operationally. Candidate cancellations and missing customer attribution limit direct revenue or retention conclusions. No causal explanation is inferred from these aggregates.", "",
    ]
    return "\n".join(lines)


def _commit_analysis(staging: Path, destination: Path) -> None:
    """Publish only approved filenames and restore previous files on failure."""

    filenames = (*OUTPUTS.values(), "analysis_summary.json", "sql_findings.md")
    backup = staging.parent / "backup"
    backup.mkdir()
    completed: list[tuple[Path, Path | None]] = []
    try:
        for index, name in enumerate(filenames):
            source = staging / name
            target = destination / name
            if not source.is_file() or source.is_symlink() or target.is_symlink():
                raise AnalysisError("Analytical output path is invalid")
            previous = backup / str(index) if target.exists() else None
            if previous is not None:
                shutil.copy2(target, previous)
            os.replace(source, target)
            completed.append((target, previous))
    except (OSError, AnalysisError) as exc:
        for target, previous in reversed(completed):
            if previous is None:
                target.unlink(missing_ok=True)
            else:
                os.replace(previous, target)
        raise AnalysisError("Analytical output publication failed") from exc


def publish_analysis(root: Path, execution: dict) -> dict:
    """Publish eight aggregate CSVs and reports after all rendering succeeds."""

    reports = root / "reports"
    directory = reports / "analysis"
    if (reports.is_symlink() or directory.is_symlink()
            or not directory.resolve().is_relative_to(root.resolve())):
        raise AnalysisError("Analytical output directory is invalid")
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".analysis-", dir=reports) as temporary:
        staging = Path(temporary) / "staging"
        staging.mkdir()
        summary = _render_analysis(staging, execution)
        _commit_analysis(staging, directory)
    return summary
