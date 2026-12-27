"""Validate the dashboard against a completed pipeline snapshot."""

import csv
import hashlib
import io
import json
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from datarefine.analysis.query_runner import OUTPUTS, QUERIES, SCHEMAS
from datarefine.currency import CURRENCY
from datarefine.gui.reports import _read, parse_months


class Stale(ValueError):
    """Artifacts belong to different runs."""


def require(condition: bool) -> None:
    """Reject inconsistent or malformed aggregate values."""
    if not condition:
        raise ValueError("Invalid aggregate")


def count(value: int) -> int:
    """Exclude booleans, negative counts and oversized payload values."""
    require(type(value) is int and 0 <= value < 10**12)
    return value


def money(value: str) -> Decimal:
    """Bound precision before exact arithmetic."""
    require(bool(re.fullmatch(r"-?[0-9]{1,15}(?:\.[0-9]{1,3})?", value)))
    return Decimal(value)


def duration(value: float) -> str:
    """Display only finite historical timings."""
    require(type(value) in (float, int) and 0 < value < 86400)
    return f"{value:.3f} s"


def snapshot(root: Path) -> dict:
    """Read each approved input once and return only aggregate display fields."""
    run = json.loads(_read(root, "pipeline/pipeline_run_summary.json"))
    hashes = {
        k: v for stage in run["stages"] for k, v in stage["output_artifacts"].items()
    }
    require(
        run["status"] == "completed"
        and run["artifact_validation_status"] == "passed"
        and run["financial_reconciliation_status"] == "passed"
    )

    def checked(name: str) -> bytes:
        data = _read(root, name)
        if hashlib.sha256(data).hexdigest() != hashes["reports/" + name]:
            raise Stale
        return data

    summary = checked("analysis/analysis_summary.json")
    analysis = json.loads(summary)
    manifest = json.loads(checked("charts/visualization_manifest.json"))
    audit = json.loads(checked("quality/cleaning_summary.json"))
    db = json.loads(checked("quality/database_reconciliation.json"))
    if (
        manifest.get("currency") != CURRENCY
        or not run["database_loading_run_id"]
        == db["run_id"]
        == analysis["database_run_id"]
        == manifest["database_loading_run_id"]
        or not audit["audit_run_id"] == db["audit_run_id"] == analysis["audit_run_id"]
        or any(
            item["processed_sha256"] != run["processed_sha256"]
            for item in (db, audit, manifest, analysis)
        )
        or manifest["analysis_run_id"] != hashlib.sha256(summary).hexdigest()
    ):
        raise Stale
    require(
        analysis["validation_status"]
        == db["status"]
        == audit["overall_audit_status"]
        == "passed"
        and money(db["financial_difference"]) == 0
    )
    bridge = analysis["financial_bridge"]
    gross = money(bridge["gross_candidate_sales"])
    net = money(bridge["net_candidate_sales"])
    require(
        gross > 0
        and net + money(bridge["other_signed_amount"])
        == money(bridge["total_signed_transaction_amount"])
        == money(db["database_financial"]["signed"])
        == money(audit["financial_reconciliation"]["processed_signed_line_amount"])
    )

    def table(index: int) -> bytes:
        name = OUTPUTS[QUERIES[index]]
        data = checked("analysis/" + name)
        if not (
            hashlib.sha256(data).hexdigest()
            == analysis["analytical_csv_sha256"][name]
            == manifest["analytical_input_sha256"][name]
        ):
            raise Stale
        return data

    raw = table(0)
    months = parse_months(raw, analysis)
    partial = [
        r["is_partial_month"] == "True"
        for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    ]
    require(partial == [True] + [False] * (len(months) - 2) + [True])
    countries = list(
        csv.DictReader(io.StringIO(table(1).decode("utf-8-sig")), strict=True)
    )
    require(0 < len(countries) <= 300 and tuple(countries[0]) == SCHEMAS[QUERIES[1]])
    places = [(r["country"], money(r["gross_candidate_sales"])) for r in countries]
    require(
        all(re.fullmatch(r"[A-Za-z .()&'-]{1,50}", k) and v >= 0 for k, v in places)
        and len({k for k, _ in places}) == len(places)
        and sum(v for _, v in places) == gross
    )
    places.sort(key=lambda p: -p[1])
    segments = analysis["rfm_segments"]
    buyers = count(analysis["eligible_identifiable_customers"])
    require(
        0 < len(segments) <= 7
        and buyers > 0
        and sum(count(s["customer_count"]) for s in segments) == buyers
        and sum(money(s["gross_candidate_sales"]) for s in segments)
        == money(analysis["identifiable_customer_gross"])
    )
    groups = [[s["segment"], s["customer_count"]] for s in segments]
    require(
        all(re.fullmatch("[A-Za-z -]{1,35}", label) for label, _ in groups)
        and len({label for label, _ in groups}) == len(groups)
    )
    products = count(analysis["products_with_qualifying_sales"])
    cutoffs = [
        count(analysis["product_concentration_thresholds"][f"products_to_{p}_pct"])
        for p in (50, 80, 90)
    ]
    counts = db["database_table_counts"]
    codes = count(counts["products"])
    rows = audit["row_reconciliation"]
    n = count(rows["retained"])
    require(
        0 < cutoffs[0] <= cutoffs[1] <= cutoffs[2] <= products <= codes
        and 0
        < n
        == counts["transaction_items"]
        == analysis["database_rows"]
        == run["loaded_record_count"]
        == run["processed_record_count"]
        and rows["passed"] is True
        and count(rows["raw"])
        == run["input_record_count"]
        == n + count(rows["removed"]) + count(rows["quarantined"])
    )
    missing = audit["missing_values"]
    before = count(missing["descriptions_before"])
    after = count(missing["descriptions_after"])
    require(
        after <= before <= rows["raw"]
        and before - after == missing["descriptions_recovered"]
    )
    retention = f"{100 * Decimal(n) / rows['raw']:.2f}"
    require(Decimal(retention) == Decimal(audit["retention_percentage"]))
    cold = "Unavailable"
    try:
        bench = json.loads(_read(root, "quality/reproducibility_benchmark.json"))
        if bench["status"] == "passed" and bench["loaded_record_count"] == n:
            cold = duration(bench["complete_elapsed_seconds"])
    except (OSError, TypeError, KeyError, ValueError):
        pass
    reused = {s["key"] for s in run["stages"] if s["status"] == "reused"}
    warm = {"cleaning", "database_load", "analysis", "visualization"} <= reused
    return {
        "identity": run["source_sha256"] if re.fullmatch("[a-f0-9]{64}",run["source_sha256"]) else "",
        "values": [
            str(n),
            str(gross),
            str(net),
            str(buyers),
            str(codes),
            str(len(places)),
            retention,
            f"{100 * Decimal(before - after) / before:.2f}" if before else "",
        ],
        "months": months,
        "groups": groups,
        "products": products,
        "cutoffs": cutoffs,
        "geography": [[k, float(100 * v / gross)] for k, v in places[:5]],
        "blanks": [before, after],
        "cold": cold,
        "warm": duration(run["duration_seconds"]) if warm else "Unavailable",
        "completed": datetime.fromisoformat(run["completed_at_utc"])
        .astimezone()
        .strftime("%d %b %Y, %H:%M %Z"),
    }
