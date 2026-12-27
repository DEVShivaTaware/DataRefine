"""Execute approved SQL analytics against one read-only database snapshot."""

import hashlib
import json
import time
from pathlib import Path

from datarefine.analysis.metrics import (
    BRIDGE_SQL,
    ELIGIBLE_CUSTOMERS_SQL,
    OVERALL_ORDERS_SQL,
    as_decimal,
    bridge_totals,
)
from datarefine.config import load_database_settings, load_settings
from datarefine.database.connection import connect
from datarefine.database.verify import verify_database

QUERIES = (
    "01_monthly_sales_performance", "02_country_performance",
    "03_product_performance", "04_customer_contribution",
    "05_monthly_growth", "06_product_cancellation_analysis",
    "07_customer_rfm_segmentation", "08_product_sales_concentration",
)
OUTPUTS = {
    QUERIES[0]: "monthly_sales_performance.csv",
    QUERIES[1]: "country_performance.csv",
    QUERIES[2]: "product_performance.csv",
    QUERIES[3]: "customer_contribution_summary.csv",
    QUERIES[4]: "monthly_growth.csv",
    QUERIES[5]: "product_cancellation_analysis.csv",
    QUERIES[6]: "customer_rfm_segments.csv",
    QUERIES[7]: "product_sales_concentration.csv",
}
SCHEMAS = dict(zip(QUERIES, (
    "month_start is_partial_month gross_candidate_sales cancellation_value net_candidate_sales total_signed_transaction_amount qualifying_purchase_invoices distinct_purchasing_customers units_sold cancelled_units average_order_value",
    "country gross_candidate_sales cancellation_value qualifying_purchase_invoices distinct_purchasing_customers net_candidate_sales average_order_value gross_contribution_pct country_rank",
    "stock_code reference_description gross_candidate_sales units_sold qualifying_invoice_count cancellation_value net_candidate_sales product_sales_rank",
    "contribution_band customer_count first_rank last_rank gross_candidate_sales cancellation_value net_candidate_sales qualifying_purchase_invoices average_order_value earliest_first_purchase_date latest_recent_purchase_date customer_gross_contribution_pct",
    "month_start is_partial_month gross_candidate_sales previous_gross_candidate_sales gross_absolute_change gross_growth_pct net_candidate_sales previous_net_candidate_sales net_absolute_change net_growth_pct gross_growth_status net_growth_status",
    "stock_code reference_description qualifying_units_sold cancellation_candidate_units qualifying_purchase_invoices cancellation_candidate_invoices cancellation_value ambiguous_c_prefix_lines cancellation_to_sales_unit_pct",
    "segment reference_date customer_count min_recency_days max_recency_days total_purchase_invoices gross_candidate_sales average_customer_monetary",
    "stock_code product_sales_rank gross_candidate_sales individual_sales_contribution_pct cumulative_sales_amount cumulative_sales_contribution_pct products_to_50_pct products_to_80_pct products_to_90_pct",
), strict=True))
SCHEMAS = {name: tuple(fields.split()) for name, fields in SCHEMAS.items()}


class AnalysisError(RuntimeError):
    """Sanitized analytics validation or execution failure."""


def approved_query(root: Path, name: str) -> str:
    """Read one exact, nonsymlinked SQL file from the approved directory."""

    if name not in QUERIES:
        raise AnalysisError("Query is not approved")
    approved_directory = root / "sql" / "analysis"
    if approved_directory.is_symlink():
        raise AnalysisError("Approved SQL directory is invalid")
    directory = approved_directory.resolve(strict=True)
    path = directory / f"{name}.sql"
    if path.is_symlink() or not path.is_file() or path.resolve().parent != directory:
        raise AnalysisError("Approved SQL file is unavailable")
    source = path.read_text(encoding="utf-8")
    if not source.lstrip().startswith("--") or not source.rstrip().endswith(";"):
        raise AnalysisError("Approved SQL file format is invalid")
    return source


def _rows(cursor) -> list[dict]:
    """Return selected columns with stable names."""

    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _sum(rows: list[dict], column: str):
    return sum((as_decimal(row[column]) for row in rows), as_decimal(0))


def _plan_summary(plan: dict) -> dict:
    """Retain structural EXPLAIN observations without row data."""

    nodes = []

    def visit(node: dict) -> None:
        nodes.append({
            "node_type": node["Node Type"],
            "estimated_rows": node.get("Plan Rows"),
            "actual_rows": node.get("Actual Rows"),
            "relation": node.get("Relation Name"),
        })
        for child in node.get("Plans", []):
            visit(child)

    visit(plan["Plan"])
    return {"execution_ms": plan["Execution Time"], "planning_ms": plan["Planning Time"], "nodes": nodes}


def execute_analysis(min_sales_units: int = 100) -> dict:
    """Verify identity, execute eight queries, and reconcile their populations."""

    if min_sales_units < 1:
        raise AnalysisError("Minimum sales units must be positive")
    settings = load_settings()
    root = settings.project_root
    audit = json.loads((root / "reports/quality/cleaning_summary.json").read_text(encoding="utf-8"))
    load = json.loads((root / "reports/quality/database_load_summary.json").read_text(encoding="utf-8"))
    if audit.get("overall_audit_status") != "passed" or load.get("outcome") not in {"loaded", "already_loaded"}:
        raise AnalysisError("Audited database load is unavailable")
    path = settings.processed_dir / "cleaned_retail.csv"
    with path.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    if checksum != audit["processed_sha256"] or checksum != load["processed_sha256"]:
        raise AnalysisError("Processed dataset identity changed")
    database = load_database_settings()
    verification = verify_database(database)
    if verification["migrations"][-1] != "005_grant_temp_staging.sql":
        raise AnalysisError("Database schema version is unexpected")
    result: dict = {"results": {}, "durations_seconds": {}, "explain": {}}
    connection = connect(database, "analyst")
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            cursor.execute(
                "SELECT COUNT(*), COALESCE(SUM(line_amount),0) FROM datarefine.transaction_items"
            )
            initial_count, initial_signed = cursor.fetchone()
            cursor.execute(
                "SELECT COUNT(*) FROM datarefine.pipeline_runs WHERE status='completed' "
                "AND processed_checksum=%s AND audit_run_id=%s AND source_checksum=%s",
                (checksum, audit["audit_run_id"], audit["source_sha256"]),
            )
            if cursor.fetchone()[0] != 1 or initial_count != load["loaded_record_count"]:
                raise AnalysisError("Loaded dataset identity does not reconcile")
            if as_decimal(initial_signed) != as_decimal(load["financial_reconciliation"]["database_signed_line_amount"]):
                raise AnalysisError("Loaded financial total changed")
            params = {"top_n": None, "min_sales_units": min_sales_units}
            for name in QUERIES:
                started = time.perf_counter()
                cursor.execute(approved_query(root, name), params)
                rows = _rows(cursor)
                if not rows or tuple(rows[0]) != SCHEMAS[name]:
                    raise AnalysisError("Analytical result schema is invalid")
                if any(tuple(row) != SCHEMAS[name] for row in rows):
                    raise AnalysisError("Analytical result rows are inconsistent")
                result["results"][name] = rows
                result["durations_seconds"][name] = round(time.perf_counter() - started, 3)
            cursor.execute(BRIDGE_SQL)
            bridge_rows = _rows(cursor)
            bridge = bridge_totals(bridge_rows)
            cursor.execute(ELIGIBLE_CUSTOMERS_SQL)
            eligible_count, identifiable_gross = cursor.fetchone()
            cursor.execute(OVERALL_ORDERS_SQL)
            overall_purchase_invoices = cursor.fetchone()[0]
            gross = as_decimal(bridge["gross_candidate_sales"])
            cancel = as_decimal(bridge["cancellation_value"])
            monthly, country, product, customer, growth, cancellations, rfm, concentration = (
                result["results"][name] for name in QUERIES
            )
            if any(_sum(rows, "gross_candidate_sales") != gross for rows in (monthly, country, product)):
                raise AnalysisError("Gross sales populations do not reconcile")
            if any(_sum(rows, "cancellation_value") != cancel for rows in (monthly, country, product)):
                raise AnalysisError("Cancellation populations do not reconcile")
            if sum(row["qualifying_purchase_invoices"] for row in country) != overall_purchase_invoices:
                raise AnalysisError("Overall invoice count does not reconcile")
            if _sum(monthly, "total_signed_transaction_amount") != as_decimal(initial_signed):
                raise AnalysisError("Monthly signed total does not reconcile")
            if _sum(customer, "gross_candidate_sales") != as_decimal(identifiable_gross):
                raise AnalysisError("Identifiable customer population does not reconcile")
            if sum(row["customer_count"] for row in customer) != eligible_count:
                raise AnalysisError("Customer band counts do not reconcile")
            if sum(row["customer_count"] for row in rfm) != eligible_count:
                raise AnalysisError("RFM segment counts do not reconcile")
            if _sum(rfm, "gross_candidate_sales") != as_decimal(identifiable_gross):
                raise AnalysisError("RFM monetary values do not reconcile")
            if [row["gross_candidate_sales"] for row in monthly] != [row["gross_candidate_sales"] for row in growth]:
                raise AnalysisError("Growth series does not reconcile")
            if _sum(concentration, "gross_candidate_sales") != gross or as_decimal(concentration[-1]["cumulative_sales_amount"]) != gross:
                raise AnalysisError("Product concentration does not reconcile")
            if len({row["stock_code"] for row in concentration}) != len(concentration):
                raise AnalysisError("Product concentration keys are repeated")
            if abs(_sum(concentration, "individual_sales_contribution_pct") - as_decimal(100)) > as_decimal("0.000001"):
                raise AnalysisError("Product contribution percentages do not reconcile")
            if abs(as_decimal(concentration[-1]["cumulative_sales_contribution_pct"]) - as_decimal(100)) > as_decimal("0.000001"):
                raise AnalysisError("Cumulative product contribution does not reconcile")
            if any(row["product_sales_rank"] != index for index, row in enumerate(concentration, 1)):
                raise AnalysisError("Product concentration ranking is inconsistent")
            if sum(int(row["flagged_duplicate_lines"]) for row in bridge_rows) != load["quality_flag_counts"]["is_exact_duplicate"]:
                raise AnalysisError("Duplicate sensitivity population does not reconcile")
            if any(as_decimal(row["deduplicated_signed_amount"]) + as_decimal(row["duplicate_signed_amount"]) != as_decimal(row["signed_amount"]) for row in bridge_rows):
                raise AnalysisError("Duplicate sensitivity amounts do not reconcile")
            if any(row["qualifying_units_sold"] < min_sales_units for row in cancellations):
                raise AnalysisError("Cancellation threshold was not applied")
            if as_decimal(bridge["total_signed_transaction_amount"]) != as_decimal(initial_signed):
                raise AnalysisError("Financial bridge does not reconcile")
            for name in (QUERIES[0], QUERIES[2]):
                cursor.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + approved_query(root, name), params)
                result["explain"][name] = _plan_summary(cursor.fetchone()[0][0])
            cursor.execute("SELECT COUNT(*), COALESCE(SUM(line_amount),0) FROM datarefine.transaction_items")
            if cursor.fetchone() != (initial_count, initial_signed):
                raise AnalysisError("Database contents changed during analysis")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    result.update({
        "bridge": bridge,
        "bridge_by_type": bridge_rows,
        "eligible_customer_count": eligible_count,
        "overall_purchase_invoices": overall_purchase_invoices,
        "overall_average_order_value": str(gross / overall_purchase_invoices) if overall_purchase_invoices else None,
        "identifiable_customer_gross": str(identifiable_gross),
        "min_sales_units": min_sales_units,
        "processed_sha256": checksum,
        "audit_run_id": audit["audit_run_id"],
        "database_run_id": load["run_id"],
        "database_rows": initial_count,
        "schema_version": verification["migrations"][-1],
        "validation_status": "passed",
    })
    return result
