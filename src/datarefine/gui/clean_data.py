"""Bounded, read-only contract for the audited flag-policy dashboard."""

import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from datarefine import audit
from datarefine.cleaning.pipeline import _new_audits
from datarefine.gui import profile_data
from datarefine.gui.explore import TYPES
from datarefine.gui.reports import _read
from datarefine.gui.snapshot import Stale, count, duration, money, require

FILES = (
    "cleaning_operations.json",
    "cleaning_summary.json",
    "cleaned_profile.json",
    "duplicate_policy_comparison.json",
    "database_reconciliation.json",
    "database_load_summary.json",
    "cleaning_log.csv",
    "before_after_comparison.csv",
    "data_quality_report.md",
)
ANALYSIS = "analysis/analysis_summary.json"


def read_files(root: Path) -> dict:
    """Use approved constants only. Never use a path supplied by a manifest."""
    names = ["quality/" + name for name in FILES] + [
        ANALYSIS,
        "pipeline/pipeline_run_summary.json",
    ]
    return {key: _read(root, key) for key in names}


def checked(raw: dict) -> dict:
    """Bind the audit artifacts to the last completed pipeline."""
    run = json.loads(
        raw["pipeline/pipeline_run_summary.json"], object_pairs_hook=profile_data.unique
    )
    require(
        run["status"] == "completed"
        and run["artifact_validation_status"] == "passed"
        and run["financial_reconciliation_status"] == "passed"
    )
    digests = {}
    for stage in run["stages"]:
        for name, digest in stage["output_artifacts"].items():
            require(digests.setdefault(name, digest) == digest)
    result = {"run": run}
    for key in [*("quality/" + n for n in FILES), ANALYSIS]:
        data = raw[key]
        if hashlib.sha256(data).hexdigest() != digests["reports/" + key]:
            raise Stale
        result[Path(key).stem] = (
            json.loads(data, object_pairs_hook=profile_data.unique)
            if key.endswith(".json")
            else data.decode("utf-8-sig").replace("\r\n", "\n")
        )
    require(bool(result["data_quality_report"].strip()))
    return result


def same(*values: object) -> None:
    """Reject values of inconsistent types as well as different values."""
    require(all(type(x) is type(values[0]) and x == values[0] for x in values))


def identities(d: dict, p: dict) -> None:
    """Validate load, audit and cleaning run provenance independently."""
    r, a, c, f, b, l, h, z = [
        d[k]
        for k in (
            "run",
            "cleaning_summary",
            "cleaning_operations",
            "cleaned_profile",
            "database_reconciliation",
            "database_load_summary",
            "analysis_summary",
            "duplicate_policy_comparison",
        )
    ]
    for field, docs in (
        ("cleaning_run_id", [a, c, f, l, z]),
        ("audit_run_id", [a, f, b, l, h]),
        ("source_sha256", [r, p, a, c, b, l, z]),
        ("processed_sha256", [r, a, c, f, b, l, h, z]),
        ("rejected_sha256", [c, a, z]),
    ):
        value = docs[0][field]
        require(
            bool(
                re.fullmatch(
                    "[0-9a-f]{64}" if field.endswith("sha256") else "[0-9a-f]{32}",
                    value,
                )
            )
        )
        if any(item[field] != value for item in docs):
            raise Stale
    if not (
        b["run_id"]
        == l["run_id"]
        == r["database_loading_run_id"]
        == h["database_run_id"]
        and r["processed_sha256"] != p["source_sha256"]
    ):
        raise Stale
    require(bool(re.fullmatch("[a-f0-9]{32}", b["run_id"])))
    require(
        a["overall_audit_status"] == b["status"] == h["validation_status"] == "passed"
        and count(b["full_field_fidelity_mismatches"]) == 0
    )
    require(
        c["duplicate_policy"]
        == a["duplicate_policy"]
        == l["duplicate_policy"]
        == "flag"
        and c["cleaning_configuration"]
        == a["cleaning_configuration"]
        == {"duplicate_policy": "flag", "iqr_multiplier": 1.5}
    )
    for timestamp in (
        c["generated_at_utc"],
        a["audit_timestamp_utc"],
        r["completed_at_utc"],
    ):
        dt = datetime.fromisoformat(timestamp)
        require(dt.utcoffset() == timedelta(0) and dt.isoformat() == timestamp)
    same(c["execution_duration_seconds"], a["cleaning_execution_duration_seconds"])
    duration(c["execution_duration_seconds"])
    duration(a["audit_execution_duration_seconds"])


def operations(d: dict, n: int) -> list[dict]:
    """Reconstruct the exact audit CSV from validated engine metadata."""
    c, a = d["cleaning_operations"], d["cleaning_summary"]
    catalog = _new_audits()
    require(len(c["operations"]) == len(catalog) == count(a["operation_count"]))
    require(set(a["transformation_level_counts"]) == set(catalog))
    for op, template in zip(c["operations"], catalog.values(), strict=True):
        for key in (
            "step_name",
            "affected_column",
            "issue_detected",
            "rule_applied",
            "justification",
        ):
            same(op[key], getattr(template, key))
        require(
            0
            <= profile_data.finite(op["execution_duration_seconds"])
            <= c["execution_duration_seconds"]
        )
        require(
            op["rows_before"] == op["rows_after"] == n
            and op["rows_removed"] == op["rows_quarantined"] == 0
        )
    log = audit.collect_operations(c, n)
    for row in log:
        values = a["transformation_level_counts"][row["operation_name"]]
        for k in (
            "rows_affected",
            "rows_modified",
            "rows_flagged",
            "rows_removed",
            "rows_quarantined",
        ):
            same(count(values[k]), row[k])
    same(d["cleaning_log"], audit._csv_content(audit.LOG_COLUMNS, log))
    return log


def validate(d: dict, p: dict) -> tuple[list, list]:
    """Accept the full-retention flag policy only. Fail closed on population changes."""
    identities(d, p)
    r, a, c, f, b, l, h, z = [
        d[k]
        for k in (
            "run",
            "cleaning_summary",
            "cleaning_operations",
            "cleaned_profile",
            "database_reconciliation",
            "database_load_summary",
            "analysis_summary",
            "duplicate_policy_comparison",
        )
    ]
    n = count(p["row_count"])
    rows = a["row_reconciliation"]
    require(rows["passed"] is True and n > 0)
    same(
        n,
        rows["raw"],
        rows["retained"],
        r["input_record_count"],
        r["processed_record_count"],
        r["loaded_record_count"],
        c["input_rows"],
        c["retained_rows"],
        f["record_count"],
        f["unique_lineage_identifiers"],
        b["database_rows"],
        b["expected_rows"],
        b["database_table_counts"]["transaction_items"],
        l["loaded_record_count"],
        l["processed_record_count"],
        l["input_record_count"],
        h["database_rows"],
        z["flag"]["rows"],
    )
    same(
        0,
        rows["removed"],
        rows["quarantined"],
        c["removed_rows"],
        c["quarantined_rows"],
        l["removed_record_count"],
        l["rejected_record_count"],
        f["invalid_essential_field_rows"],
    )
    same(a["retention_percentage"], audit.percentage(rows["retained"], n))
    flags = b["database_quality_flags"]
    require(flags == b["expected_quality_flags"] == l["quality_flag_counts"])
    checks = a["validation_results"]
    require(
        all(
            checks[k] is True
            for k in (
                "source_checksums_match",
                "output_checksums_match_cleaning_run",
                "lineage_unique",
                "source_positions_reconciled",
            )
        )
    )
    same(
        0,
        checks["raw_invalid_dates"],
        checks["raw_invalid_numeric_rows"],
        checks["raw_invalid_essential_rows"],
        p["invoice_date"]["invalid_nonblank_count"],
    )
    log = operations(d, n)
    ops = {o["step_name"]: o for o in c["operations"]}
    m = a["missing_values"]
    blank = p["blank_cells_per_column"]
    before = blank["Description"]
    after = count(f["missing_descriptions"])
    recovered = count(m["descriptions_recovered"])
    same(
        before,
        c["missing_description_before"],
        m["descriptions_before"],
        after + recovered,
    )
    same(
        after,
        flags["missing_description"],
        m["descriptions_after"],
        c["missing_description_after"],
    )
    same(
        recovered,
        c["descriptions_recovered"],
        flags["description_imputed"],
        ops["description_recovery"]["rows_affected"],
    )
    same(
        ops["description_recovery"]["detail_counts"],
        {"missing_before": before, "missing_after": after},
    )
    missing = blank["Customer ID"]
    same(
        missing,
        m["missing_customer_after"],
        f["missing_customer_identifiers"],
        c["missing_customer_rows"],
        flags["missing_customer"],
        ops["customer_pseudonymization"]["rows_flagged"],
    )
    same(n - missing, ops["customer_pseudonymization"]["rows_affected"])
    same(
        p["distinct_nonblank_values_per_column"]["Customer ID"],
        f["distinct_pseudonymous_customers"],
        a["privacy"]["distinct_pseudonymous_customers"],
        c["distinct_customer_keys"],
        b["database_table_counts"]["customers"],
    )
    require(
        a["privacy"]["original_customer_id_column_absent"] is True
        and f["logical_types"] == audit.LOGICAL_TYPES
    )
    duplicates = p["duplicate_rows_after_first"]
    same(
        duplicates,
        c["duplicate_flags"],
        f["original_exact_duplicate_flags"],
        flags["is_exact_duplicate"],
        ops["exact_duplicates"]["rows_affected"],
        ops["duplicate_policy"]["rows_flagged"],
        z["duplicate_rows_after_first"],
    )
    same(z, a["duplicate_policy_comparison"])
    same(n - duplicates, z["remove"]["rows"])
    count(z["remove"]["rows"])
    text = a["text_quality"]
    normalized = count(text["raw_rows_requiring_normalization"])
    fields = c["text_changed_rows_by_column"]
    require(
        set(fields) <= {"Description", "Invoice", "Country", "StockCode"}
        and normalized <= n
        and all(count(x) <= normalized for x in fields.values())
        and sum(fields.values()) >= normalized
    )
    same(fields, ops["text_standardization"]["detail_counts"])
    same(normalized, ops["text_standardization"]["rows_affected"])
    same(0, text["processed_rows_requiring_normalization"])
    classes = c["classification_counts"]
    require(set(classes) <= set(TYPES) and sum(map(count, classes.values())) == n)
    for group in [
        a["transaction_classification_counts"],
        f["transaction_classification_counts"],
        b["database_classification_counts"],
        b["expected_classification_counts"],
        l["classification_counts"],
        ops["business_classification"]["detail_counts"],
    ]:
        require(group == classes and sum(map(count, group.values())) == n)
    out = ops["outlier_flagging"]
    bounds = out["thresholds"]
    same(bounds["multiplier"], 1.5)
    for key in ("quantity", "price"):
        s = p["extended"]["numeric_descriptive"][key.title()]
        same(
            s["iqr_outlier_count"],
            c[key + "_outliers"],
            a["outlier_statistics"][key],
            f[key + "_outlier_flags"],
            flags["is_" + key + "_outlier"],
            out["detail_counts"][key],
        )
        for side in ("lower", "upper"):
            same(bounds[key + "_" + side], s["iqr_" + side + "_fence"])
    q, price = c["quantity_outliers"], c["price_outliers"]
    require(
        max(q, price)
        <= out["rows_affected"]
        == out["rows_flagged"]
        <= min(n, q + price)
    )
    amount = a["financial_reconciliation"]
    raw = money(amount["raw_valid_signed_line_amount"])
    processed = money(amount["processed_signed_line_amount"])
    same(0, amount["raw_malformed_monetary_rows"])
    same(
        money("0"),
        money(amount["removed_signed_line_amount"]),
        money(amount["quarantined_signed_line_amount"]),
        money(amount["difference"]),
        money(b["financial_difference"]),
        money(l["financial_reconciliation"]["difference"]),
        audit.reconcile_finances(raw, processed, money("0"), money("0")),
    )
    same(
        raw,
        processed,
        *map(
            money,
            [
                c["retained_line_amount_total"],
                f["signed_line_amount_total"],
                z["flag"]["signed_line_amount_total"],
                b["database_financial"]["signed"],
                l["financial_reconciliation"]["database_signed_line_amount"],
                h["financial_bridge"]["total_signed_transaction_amount"],
            ],
        ),
    )
    same(
        raw - money(z["remove"]["signed_line_amount_total"]),
        money(z["difference_signed_line_amount"]),
    )
    source = {
        "raw_missing_description": before,
        "raw_missing_customer": missing,
        "raw_text_issues": normalized,
        "raw_duplicates": duplicates,
        "raw_invalid_date": checks["raw_invalid_dates"],
        "raw_invalid_numeric": checks["raw_invalid_numeric_rows"],
        "raw_signed_line_amount": raw,
        "output_population_raw_missing_description": before,
        "output_population_raw_text_issues": normalized,
    }
    output = {
        "processed_missing_description": after,
        "processed_missing_customer": missing,
        "processed_text_issues": text["processed_rows_requiring_normalization"],
        "processed_is_exact_duplicate": duplicates,
        "processed_is_quantity_outlier": q,
        "processed_is_price_outlier": price,
        "processed_signed_line_amount": processed,
        "unique_lineage_ids": n,
        "quarantined_missing_customer": rows["quarantined"],
        "processed_description_imputed": recovered,
        "quarantined_description_imputed": rows["quarantined"],
    }
    positions = {key: rows[key] for key in ("retained", "removed", "quarantined")}
    same(a["quality_indicators"], audit.calculate_indicators(source, output, positions))
    comparisons = audit._comparison_rows(source, output, positions, c)
    same(
        d["before_after_comparison"],
        audit._csv_content(tuple(comparisons[0]), comparisons),
    )
    return log, comparisons
