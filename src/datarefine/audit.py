"""Independent, aggregate audit of a completed DataRefine cleaning run."""

import csv
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from datarefine.acquisition import sha256_file
from datarefine.cleaning.date_standardization import parse_invoice_date
from datarefine.cleaning.duplicates import exact_row_value, source_line_id
from datarefine.cleaning.numeric_validation import (
    line_amount,
    parse_price,
    parse_quantity,
)
from datarefine.cleaning.pipeline import PROCESSED_COLUMNS, REJECTED_COLUMNS
from datarefine.cleaning.text_standardization import (
    normalize_country,
    normalize_description,
    normalize_invoice,
    normalize_stock_code,
)
from datarefine.config import Settings
from datarefine.currency import CURRENCY_NOTE, sterling
from datarefine.validation import EXPECTED_COLUMNS, validate_csv_file

HEX_64 = re.compile(r"[0-9a-f]{64}\Z")
LOG_COLUMNS = (
    "pipeline_run_id", "step_number", "operation_name", "timestamp_utc",
    "affected_column", "detected_issue", "applied_cleaning_rule", "rows_before",
    "rows_after", "rows_affected", "rows_modified", "rows_flagged",
    "rows_removed", "rows_quarantined", "execution_duration_seconds",
    "transformation_justification", "relevant_thresholds", "detail_counts",
)
SOURCE_MODIFICATION_STEPS = {
    "text_standardization", "date_standardization", "description_recovery",
    "customer_pseudonymization",
}
LOGICAL_TYPES = {
    "transaction_line_id": "sha256_hex_text", "source_row_number": "positive_integer",
    "invoice_number": "text", "stock_code": "text", "description": "nullable_text",
    "quantity": "integer", "invoice_date": "iso_datetime_without_timezone",
    "unit_price": "decimal_text", "customer_key": "nullable_hmac_sha256_hex_text",
    "country": "text", "line_amount": "decimal_text",
    "transaction_type": "candidate_category_text",
    **{name: "boolean_text" for name in PROCESSED_COLUMNS if name.startswith(("is_", "has_", "missing_", "description_imputed"))},
}


class AuditError(ValueError):
    """A privacy-safe audit failure."""


def percentage(numerator: int, denominator: int) -> str | None:
    """Return an exact two-decimal percentage; undefined for zero denominator."""

    if numerator < 0 or denominator < 0 or numerator > denominator:
        raise AuditError("Invalid percentage numerator or denominator")
    if denominator == 0:
        return None
    return str((Decimal(numerator) * 100 / denominator).quantize(Decimal("0.01")))


def reconcile_positions(status: bytearray, expected: int) -> dict[str, int]:
    """Count mutually exclusive retained, quarantined, and removed positions."""

    if len(status) != expected + 1 or status[0] != 0:
        raise AuditError("Invalid source position index")
    retained = status.count(1)
    quarantined = status.count(2)
    removed = status.count(0) - 1
    if retained + quarantined + removed != expected:
        raise AuditError("Source row reconciliation failed")
    return {"retained": retained, "quarantined": quarantined, "removed": removed}


def reconcile_finances(
    raw: Decimal, processed: Decimal, removed: Decimal, quarantined: Decimal,
) -> Decimal:
    """Return exact difference and reject any signed monetary imbalance."""

    difference = raw - processed - removed - quarantined
    if difference != 0:
        raise AuditError("Signed line amounts do not reconcile")
    return difference


def _approved(path: Path, directory: Path) -> Path:
    if (path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())
            or directory.is_symlink() or (hasattr(directory, "is_junction") and directory.is_junction())):
        raise AuditError("Audit input uses an unsupported link")
    resolved = path.resolve(strict=False)
    if not resolved.is_relative_to(directory.resolve()):
        raise AuditError("Audit path is outside its approved directory")
    if not resolved.is_file():
        raise AuditError("Required audit input is missing")
    return resolved


def _json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise AuditError("Invalid audit metadata document")
    return data


def collect_operations(cleaning: dict, source_rows: int) -> list[dict]:
    """Validate and enrich the cleaning engine's structured operation records."""

    operations = cleaning.get("operations")
    if not isinstance(operations, list) or not operations:
        raise AuditError("Cleaning operation metadata is missing")
    names: set[str] = set()
    result = []
    required = (
        "step_name", "affected_column", "issue_detected", "rule_applied",
        "justification", "rows_before", "rows_after", "rows_affected",
        "rows_flagged", "rows_removed", "rows_quarantined",
        "execution_duration_seconds", "thresholds", "detail_counts",
    )
    for number, operation in enumerate(operations, 1):
        if not isinstance(operation, dict) or any(key not in operation for key in required):
            raise AuditError("Incomplete cleaning operation metadata")
        name = operation["step_name"]
        if not isinstance(name, str) or name in names:
            raise AuditError("Duplicate or invalid cleaning operation name")
        names.add(name)
        for key in ("rows_before", "rows_after", "rows_affected", "rows_flagged", "rows_removed", "rows_quarantined"):
            value = operation[key]
            if type(value) is not int or not 0 <= value <= source_rows:
                raise AuditError("Invalid cleaning operation row count")
        duration = operation["execution_duration_seconds"]
        if not isinstance(duration, (int, float)) or not 0 <= duration < float("inf"):
            raise AuditError("Invalid cleaning operation duration")
        if not isinstance(operation["thresholds"], dict) or not isinstance(operation["detail_counts"], dict):
            raise AuditError("Invalid cleaning operation details")
        modified = operation["rows_affected"] if name in SOURCE_MODIFICATION_STEPS else 0
        result.append({
            "pipeline_run_id": cleaning["cleaning_run_id"],
            "step_number": number,
            "operation_name": name,
            "timestamp_utc": cleaning["generated_at_utc"],
            "affected_column": operation["affected_column"],
            "detected_issue": operation["issue_detected"],
            "applied_cleaning_rule": operation["rule_applied"],
            "rows_before": operation["rows_before"],
            "rows_after": operation["rows_after"],
            "rows_affected": operation["rows_affected"],
            "rows_modified": modified,
            "rows_flagged": operation["rows_flagged"],
            "rows_removed": operation["rows_removed"],
            "rows_quarantined": operation["rows_quarantined"],
            "execution_duration_seconds": duration,
            "transformation_justification": operation["justification"],
            "relevant_thresholds": json.dumps(operation["thresholds"], sort_keys=True),
            "detail_counts": json.dumps(operation["detail_counts"], sort_keys=True),
        })
    return result


def _output_scan(
    processed: Path, rejected: Path, source_sha: str, source_rows: int,
) -> tuple[dict, bytearray, bytearray, bytearray, bytearray]:
    """Read both outputs, validate their schema and lineage, and profile actual values."""

    status = bytearray(source_rows + 1)
    duplicate_at = bytearray(source_rows + 1)
    missing_customer_at = bytearray(source_rows + 1)
    imputed_at = bytearray(source_rows + 1)
    line_ids: set[str] = set()
    customer_keys: set[str] = set()
    processed_customer_keys: set[str] = set()
    counts: Counter[str] = Counter()
    classifications: Counter[str] = Counter()
    amounts = {"processed": Decimal(0), "quarantined": Decimal(0)}
    for path, expected_columns, category, marker in (
        (processed, PROCESSED_COLUMNS, "processed", 1),
        (rejected, REJECTED_COLUMNS, "quarantined", 2),
    ):
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle, strict=True)
            if tuple(reader.fieldnames or ()) != expected_columns:
                raise AuditError("Output schema does not match the documented columns")
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise AuditError("Output row width is invalid")
                try:
                    position = int(row["source_row_number"])
                except ValueError as exc:
                    raise AuditError("Output source position is invalid") from exc
                if not 1 <= position <= source_rows or status[position]:
                    raise AuditError("Overlapping, repeated, or out-of-range source position")
                line_id = row["transaction_line_id"]
                if line_id in line_ids or line_id != source_line_id(source_sha, position):
                    raise AuditError("Duplicate or incorrect transaction-line identifier")
                line_ids.add(line_id)
                status[position] = marker
                counts[category] += 1
                for flag in ("missing_customer", "missing_description", "description_imputed", "is_exact_duplicate", "is_quantity_outlier", "is_price_outlier"):
                    if row[flag] not in {"true", "false"}:
                        raise AuditError("Invalid output quality flag")
                    counts[f"{category}_{flag}"] += row[flag] == "true"
                duplicate_at[position] = row["is_exact_duplicate"] == "true"
                missing_customer_at[position] = row["missing_customer"] == "true"
                imputed_at[position] = row["description_imputed"] == "true"
                key = row["customer_key"]
                if (not key) != (row["missing_customer"] == "true") or (key and not HEX_64.fullmatch(key)):
                    raise AuditError("Customer pseudonym or missing flag is invalid")
                if key:
                    customer_keys.add(key)
                    if marker == 1:
                        processed_customer_keys.add(key)
                if (not row["description"]) != (row["missing_description"] == "true"):
                    raise AuditError("Description missing flag is invalid")
                if marker == 1:
                    if not all(row[field] for field in ("invoice_number", "stock_code", "invoice_date", "quantity", "unit_price", "country")):
                        raise AuditError("Processed essential field is blank")
                    if parse_invoice_date(row["invoice_date"]) is None:
                        raise AuditError("Processed invoice date is invalid")
                    if any((normalize_invoice(row["invoice_number"]) != row["invoice_number"], normalize_stock_code(row["stock_code"]) != row["stock_code"], normalize_description(row["description"]) != row["description"], normalize_country(row["country"]) != row["country"])):
                        counts["processed_text_issues"] += 1
                    classifications[row["transaction_type"]] += 1
                else:
                    if not row["quarantine_reason"]:
                        raise AuditError("Rejected row lacks a quarantine reason")
                quantity = parse_quantity(row["quantity"])
                price = parse_price(row["unit_price"])
                if marker == 1 and (quantity is None or price is None):
                    raise AuditError("Processed numeric value is invalid")
                expected_amount = line_amount(quantity, price) if quantity is not None and price is not None else None
                if expected_amount is None:
                    if row["line_amount"]:
                        raise AuditError("Invalid output monetary value")
                else:
                    try:
                        actual_amount = Decimal(row["line_amount"])
                    except InvalidOperation as exc:
                        raise AuditError("Invalid output line amount") from exc
                    if actual_amount != expected_amount:
                        raise AuditError("Output line amount does not match quantity times price")
                    amounts[category] += actual_amount
    for category in ("processed", "quarantined"):
        for flag in ("missing_customer", "missing_description", "description_imputed", "is_exact_duplicate", "is_quantity_outlier", "is_price_outlier"):
            counts.setdefault(f"{category}_{flag}", 0)
    counts.setdefault("processed_text_issues", 0)
    return ({
        **dict(counts),
        "distinct_customer_keys": len(customer_keys),
        "distinct_processed_customer_keys": len(processed_customer_keys),
        "classification_counts": dict(classifications),
        "processed_signed_line_amount": str(amounts["processed"]),
        "quarantined_signed_line_amount": str(amounts["quarantined"]),
        "unique_lineage_ids": len(line_ids),
        "column_count": len(PROCESSED_COLUMNS),
        "logical_types": LOGICAL_TYPES,
    }, status, duplicate_at, missing_customer_at, imputed_at)


def _raw_scan(
    source: Path, source_rows: int, status: bytearray, duplicate_at: bytearray,
    missing_customer_at: bytearray, imputed_at: bytearray,
) -> dict:
    """Independently inspect original rows and infer excluded-row monetary impact."""

    counts: Counter[str] = Counter()
    amounts = {"raw": Decimal(0), "processed": Decimal(0), "quarantined": Decimal(0), "removed": Decimal(0), "valid_duplicate": Decimal(0)}
    position = 0
    with tempfile.TemporaryDirectory(prefix=".audit-index-", dir=source.parent) as directory, closing(sqlite3.connect(Path(directory) / "seen.sqlite3")) as connection, source.open("r", encoding="utf-8", newline="") as handle:
        connection.execute("CREATE TABLE seen (row_text TEXT PRIMARY KEY) WITHOUT ROWID")
        reader = csv.reader(handle, strict=True)
        if tuple(next(reader)) != EXPECTED_COLUMNS:
            raise AuditError("Raw schema changed during audit")
        for position, row in enumerate(reader, 1):
            if position > source_rows or len(row) != len(EXPECTED_COLUMNS):
                raise AuditError("Raw row count or width changed during audit")
            invoice, stock, description, quantity_text, date_text, price_text, customer, country = row
            before = connection.total_changes
            connection.execute("INSERT OR IGNORE INTO seen VALUES (?)", (exact_row_value(row),))
            duplicate = connection.total_changes == before
            if duplicate != bool(duplicate_at[position]) and status[position]:
                raise AuditError("Original-row duplicate flag does not match source")
            counts["raw_duplicates"] += duplicate
            counts["raw_missing_description"] += description == ""
            counts["raw_missing_customer"] += customer == ""
            if status[position]:
                counts["output_population_raw_missing_description"] += description == ""
            if (customer == "") != bool(missing_customer_at[position]) and status[position]:
                raise AuditError("Missing customer flag does not match source")
            if imputed_at[position] and normalize_description(description):
                raise AuditError("Description imputation flag conflicts with source")
            normalized = (normalize_invoice(invoice), normalize_stock_code(stock), normalize_description(description), normalize_country(country))
            text_issue = any(a != b for a, b in zip((invoice, stock, description, country), normalized, strict=True))
            counts["raw_text_issues"] += text_issue
            if status[position]:
                counts["output_population_raw_text_issues"] += text_issue
            quantity = parse_quantity(quantity_text)
            price = parse_price(price_text)
            date_valid = parse_invoice_date(date_text) is not None
            counts["raw_invalid_date"] += not date_valid
            counts["raw_invalid_numeric"] += quantity is None or price is None
            essential_valid = all(normalized[index] for index in (0, 1, 3)) and date_valid and quantity is not None and price is not None
            counts["raw_invalid_essential"] += not essential_valid
            if status[position] == 1 and not essential_valid:
                raise AuditError("Invalid raw essential row was retained")
            if status[position] == 2 and essential_valid:
                raise AuditError("Valid raw essential row was quarantined")
            if status[position] == 0 and (not duplicate or not essential_valid):
                raise AuditError("Removed row is not a valid exact duplicate")
            if quantity is not None and price is not None:
                amount = line_amount(quantity, price)
                amounts["raw"] += amount
                amounts[{1: "processed", 2: "quarantined", 0: "removed"}[status[position]]] += amount
                if duplicate and essential_valid:
                    amounts["valid_duplicate"] += amount
            else:
                counts["raw_malformed_monetary_rows"] += 1
        if position != source_rows:
            raise AuditError("Raw row count changed during audit")
    for name in ("raw_duplicates", "raw_missing_description", "raw_missing_customer", "raw_text_issues", "raw_invalid_date", "raw_invalid_numeric", "raw_invalid_essential", "raw_malformed_monetary_rows", "output_population_raw_missing_description", "output_population_raw_text_issues"):
        counts.setdefault(name, 0)
    return {**dict(counts), **{f"{key}_signed_line_amount": str(value) for key, value in amounts.items()}}


def _indicator(numerator: int, denominator: int, definition: str) -> dict:
    return {"numerator": numerator, "denominator": denominator, "percentage": percentage(numerator, denominator), "definition": definition}


def calculate_indicators(raw: dict, output: dict, rows: dict) -> dict[str, dict]:
    """Calculate explicit numerator/denominator quality indicators."""

    source = sum(rows.values())
    retained = rows["retained"]
    nonblank_output_ids = retained + rows["quarantined"] - output["processed_missing_customer"] - output["quarantined_missing_customer"]
    return {
        "data_retention": _indicator(retained, source, "Retained processed rows / raw rows"),
        "missing_description_recovery": _indicator(output["processed_description_imputed"] + output["quarantined_description_imputed"], raw["output_population_raw_missing_description"], "Output rows with an imputed description / raw blank descriptions among output positions"),
        "essential_field_completeness": _indicator(retained, retained, "Processed rows with all essential fields / processed rows"),
        "valid_date": _indicator(source - raw["raw_invalid_date"], source, "Raw rows with valid explicit InvoiceDate / raw rows"),
        "valid_numeric": _indicator(source - raw["raw_invalid_numeric"], source, "Raw rows with valid Quantity and Price / raw rows"),
        "unique_lineage_identifier": _indicator(output["unique_lineage_ids"], retained + rows["quarantined"], "Unique output line IDs / all output rows"),
        "text_normalization_coverage": _indicator(raw["output_population_raw_text_issues"] - output["processed_text_issues"], raw["output_population_raw_text_issues"], "Output positions that required source text normalization and no longer require it / output positions that required it"),
        "duplicate_flag": _indicator(output["processed_is_exact_duplicate"], retained, "Retained rows flagged as original eight-column repeats / retained rows"),
        "quantity_outlier": _indicator(output["processed_is_quantity_outlier"], retained, "Retained rows with quantity IQR flag / retained rows"),
        "price_outlier": _indicator(output["processed_is_price_outlier"], retained, "Retained rows with price IQR flag / retained rows"),
        "customer_identification": _indicator(retained - output["processed_missing_customer"], retained, "Retained rows with a nonblank pseudonymous customer key / retained rows"),
        "privacy_transformation": _indicator(nonblank_output_ids, nonblank_output_ids, "Output rows with nonblank original customer ID replaced by HMAC / output rows with nonblank original customer ID"),
    }


def _comparison_rows(raw: dict, output: dict, rows: dict, cleaning: dict) -> list[dict]:
    source = sum(rows.values())
    mapping = (
        ("records", source, rows["retained"], source, "Raw rows versus retained processed rows", "Quarantine and removal are shown separately"),
        ("missing_descriptions", raw["raw_missing_description"], output["processed_missing_description"], source, "Blank Description cells in raw versus retained processed records", "Some blanks are conservatively recovered"),
        ("missing_customer_identifiers", raw["raw_missing_customer"], output["processed_missing_customer"], source, "Blank original Customer ID versus blank customer_key", "Missing IDs are intentionally retained"),
        ("text_normalization_candidates", raw["raw_text_issues"], output["processed_text_issues"], source, "Rows changed by documented text normalization in raw versus remaining processed", "Normalized values are idempotent"),
        ("exact_duplicate_flags", raw["raw_duplicates"], output["processed_is_exact_duplicate"], source, "Original eight-column repeated rows versus retained duplicate flags", "Duplicates are intentionally flagged under default policy"),
        ("invalid_dates", raw["raw_invalid_date"], 0, source, "Unparseable raw dates versus retained processed dates", "Invalid essential values are quarantined"),
        ("invalid_numeric", raw["raw_invalid_numeric"], 0, source, "Malformed raw Quantity or Price versus retained processed", "Malformed numeric rows are quarantined"),
        ("quantity_outliers", cleaning["quantity_outliers"], output["processed_is_quantity_outlier"], source, "IQR quantity flags before and after retention", "Outliers are intentionally retained and flagged"),
        ("price_outliers", cleaning["price_outliers"], output["processed_is_price_outlier"], source, "IQR price flags before and after retention", "Outliers are intentionally retained and flagged"),
        ("direct_customer_identifiers", source - raw["raw_missing_customer"], 0, source, "Nonblank raw Customer ID values versus original ID fields in processed output", "Direct identifiers are replaced by HMAC keys"),
        ("signed_line_amount", Decimal(raw["raw_signed_line_amount"]), Decimal(output["processed_signed_line_amount"]), source, "Exact raw valid signed amount versus retained signed amount", "Difference is allocated to removed and quarantined rows; not final revenue"),
    )
    result = []
    for name, before, after, denominator, definition, interpretation in mapping:
        difference = after - before
        change = str((Decimal(difference) * 100 / before).quantize(Decimal("0.01"))) if before else ""
        result.append({"metric": name, "raw_value": str(before), "processed_value": str(after), "absolute_change": str(difference), "percentage_change": change, "denominator": denominator, "metric_definition": definition, "interpretation": interpretation})
    return result


def _safe_csv_text(value: object) -> str:
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else text


def _csv_content(columns: tuple[str, ...], records: list[dict]) -> str:
    import io

    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    text_columns = {"pipeline_run_id", "operation_name", "timestamp_utc", "affected_column", "detected_issue", "applied_cleaning_rule", "transformation_justification", "metric", "metric_definition", "interpretation"}
    for record in records:
        writer.writerow({key: _safe_csv_text(record[key]) if key in text_columns else record[key] for key in columns})
    return buffer.getvalue()


def _markdown(summary: dict, comparisons: list[dict]) -> str:
    rows = summary["row_reconciliation"]
    money = summary["financial_reconciliation"]
    indicators = summary["quality_indicators"]
    classification = summary["transaction_classification_counts"]
    sections = [
        "# DataRefine Data Quality Audit", "",
        "## Executive summary", "",
        f"Audit **{summary['overall_audit_status']}** for cleaning run `{summary['cleaning_run_id']}`. {rows['raw']} raw rows yielded {rows['retained']} retained, {rows['removed']} removed, and {rows['quarantined']} quarantined rows. Signed line amounts reconcile exactly; these amounts are not final revenue.", "",
        "## Dataset overview", "",
        f"Source SHA-256: `{summary['source_sha256']}`. Processed SHA-256: `{summary['processed_sha256']}`. Processed schema has {summary['processed_column_count']} columns and {rows['retained']} rows.", "",
        "## Cleaning methodology", "",
        f"The cleaning run used `{summary['duplicate_policy']}` for exact source duplicates and an IQR multiplier of {summary['cleaning_configuration']['iqr_multiplier']}. The audit independently scanned original, processed, and rejected CSVs. Operation counts are aggregate and may overlap across steps. Each cleaning log timestamp records when the operation metadata was captured after the run; per-step durations come from the cleaning engine.", "",
        "## Before-and-after comparison", "",
        "| Metric | Raw | Processed | Change | Interpretation |", "| --- | ---: | ---: | ---: | --- |",
    ]
    for item in comparisons:
        values = [item[key] for key in ("raw_value", "processed_value", "absolute_change")]
        if item["metric"] == "signed_line_amount":
            values = [sterling(value) for value in values]
        sections.append(f"| {item['metric']} | {' | '.join(map(str, values))} | {item['interpretation']} |")
    sections += [
        "", "## Missing value handling", "",
        f"Descriptions recovered: {summary['missing_values']['descriptions_recovered']} of {summary['missing_values']['descriptions_before']} blank source descriptions ({indicators['missing_description_recovery']['percentage']}%). {summary['missing_values']['descriptions_after']} remain blank in processed output. Missing customer identifiers in processed output: {summary['missing_values']['missing_customer_after']}.", "",
        "## Duplicate policy and financial impact", "",
        f"Original exact repeats: {summary['duplicate_policy_comparison']['duplicate_rows_after_first']}. The flag policy retains {summary['duplicate_policy_comparison']['flag']['rows']} valid rows with signed amount {sterling(summary['duplicate_policy_comparison']['flag']['signed_line_amount_total'])}; removal retains {summary['duplicate_policy_comparison']['remove']['rows']} with signed amount {sterling(summary['duplicate_policy_comparison']['remove']['signed_line_amount_total'])}. Signed difference: {sterling(summary['duplicate_policy_comparison']['difference_signed_line_amount'])}. Repeats may be legitimate.", "",
        "## Text normalization results", "",
        f"Raw rows requiring documented normalization: {summary['text_quality']['raw_rows_requiring_normalization']}; remaining processed rows: {summary['text_quality']['processed_rows_requiring_normalization']}.", "",
        "## Date and numeric validation", "",
        f"Invalid raw dates: {summary['validation_results']['raw_invalid_dates']}; invalid raw numeric rows: {summary['validation_results']['raw_invalid_numeric_rows']}; malformed monetary rows: {summary['financial_reconciliation']['raw_malformed_monetary_rows']}. Invalid essential rows are quarantined.", "",
        "## Outlier handling", "",
        f"Quantity flags: {summary['outlier_statistics']['quantity']}; price flags: {summary['outlier_statistics']['price']}. Values are retained without clipping.", "",
        "## Transaction classification", "",
    ]
    sections += [f"- `{name}`: {count}" for name, count in sorted(classification.items())]
    sections += [
        "", "## Customer privacy protection", "",
        f"The processed output contains {summary['privacy']['distinct_pseudonymous_customers']} distinct HMAC customer keys and no original Customer ID column. Missing IDs remain null. Pseudonymization does not guarantee anonymity.", "",
        "## Row reconciliation", "",
        f"{rows['raw']} = {rows['retained']} + {rows['removed']} + {rows['quarantined']}. Output lineage identifiers and source positions are unique; original duplicate flags match the eight-column source definition.", "",
        "## Financial reconciliation", "", CURRENCY_NOTE, "",
        f"Raw valid signed amount {sterling(money['raw_valid_signed_line_amount'])} = processed {sterling(money['processed_signed_line_amount'])} + removed {sterling(money['removed_signed_line_amount'])} + quarantined {sterling(money['quarantined_signed_line_amount'])}; difference {sterling(money['difference'])}. Rows with malformed Quantity or Price have no computable amount and are excluded from this monetary equation while remaining in row reconciliation.", "",
        "## Data quality indicators", "",
        "| Indicator | Numerator | Denominator | Percentage | Definition |", "| --- | ---: | ---: | ---: | --- |",
    ]
    sections += [f"| {name} | {item['numerator']} | {item['denominator']} | {item['percentage'] if item['percentage'] is not None else 'undefined'} | {item['definition']} |" for name, item in indicators.items()]
    sections += [
        "", "## Remaining limitations", "",
        *[f"- {item}" for item in summary["remaining_limitations"]],
        "", "## Audit conclusion", "",
        f"Status: **{summary['overall_audit_status']}**. The checks passed for the exact source and processed checksums above. This report describes one cleaning run and cannot certify the business meaning of candidate events or final revenue.", "",
    ]
    return "\n".join(sections)


def _publish_reports(directory: Path, content: dict[str, str]) -> None:
    """Stage every complete report before replacing targets, restoring on failure."""

    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".audit-stage-", dir=directory) as temporary:
        stage = Path(temporary)
        for name, body in content.items():
            (stage / name).write_text(body, encoding="utf-8", newline="")
        backups: dict[str, Path] = {}
        published: list[str] = []
        try:
            for name in content:
                target = directory / name
                if target.exists():
                    backup = stage / f"{name}.backup"
                    shutil.copy2(target, backup)
                    backups[name] = backup
                os.replace(stage / name, target)
                published.append(name)
        except OSError:
            for name in reversed(published):
                target = directory / name
                if name in backups:
                    os.replace(backups[name], target)
                else:
                    target.unlink(missing_ok=True)
            raise


def audit_dataset(settings: Settings) -> dict:
    """Validate the associated cleaning run and publish aggregate audit reports."""

    started = time.perf_counter()
    report_dir = settings.reports_dir / "quality"
    metadata = _json(_approved(report_dir / "dataset_metadata.json", report_dir))
    profile = _json(_approved(report_dir / "quality_profile.json", report_dir))
    cleaning = _json(_approved(report_dir / "cleaning_operations.json", report_dir))
    comparison = _json(_approved(report_dir / "duplicate_policy_comparison.json", report_dir))
    source = _approved(settings.raw_dir / metadata["generated_csv_filename"], settings.raw_dir)
    workbook = _approved(settings.raw_dir / metadata["original_filename"], settings.raw_dir)
    processed = _approved(settings.processed_dir / "cleaned_retail.csv", settings.processed_dir)
    rejected = _approved(settings.rejected_dir / "quarantined_retail.csv", settings.rejected_dir)
    source_rows = validate_csv_file(source, settings.raw_dir, settings.max_input_file_size_bytes)
    source_sha = sha256_file(source)
    processed_sha = sha256_file(processed)
    rejected_sha = sha256_file(rejected)
    if (source_sha != metadata["generated_csv_sha256"] or source_sha != profile["source_sha256"] or source_sha != cleaning["source_sha256"] or source_sha != comparison["source_sha256"] or source_rows != metadata["combined_record_count"] or source_rows != profile["row_count"] or sha256_file(workbook) != metadata["original_sha256"]):
        raise AuditError("Source identity or row count does not match metadata")
    if not cleaning.get("cleaning_run_id") or any(cleaning.get(key) != value for key, value in (("processed_sha256", processed_sha), ("rejected_sha256", rejected_sha))) or any(comparison.get(key) != cleaning.get(key) for key in ("cleaning_run_id", "processed_sha256", "rejected_sha256")):
        raise AuditError("Cleaning metadata does not match current output files")
    operations = collect_operations(cleaning, source_rows)
    output, status, duplicate_at, missing_customer_at, imputed_at = _output_scan(processed, rejected, source_sha, source_rows)
    rows = reconcile_positions(status, source_rows)
    raw = _raw_scan(source, source_rows, status, duplicate_at, missing_customer_at, imputed_at)
    if cleaning["duplicate_policy"] == "flag" and rows["removed"]:
        raise AuditError("Flag policy unexpectedly removed source rows")
    if cleaning["duplicate_policy"] == "remove" and rows["removed"] != raw["raw_duplicates"] - output["quarantined_is_exact_duplicate"]:
        raise AuditError("Removal policy count does not match exact duplicates")
    observed = {
        "missing_customer": output["processed_missing_customer"] + output["quarantined_missing_customer"],
        "missing_description_after": output["processed_missing_description"] + output["quarantined_missing_description"],
        "descriptions_recovered": output["processed_description_imputed"] + output["quarantined_description_imputed"],
        "quantity_outliers": output["processed_is_quantity_outlier"] + output["quarantined_is_quantity_outlier"],
        "price_outliers": output["processed_is_price_outlier"] + output["quarantined_is_price_outlier"],
        "distinct_customer_keys": output["distinct_customer_keys"],
    }
    reported = {
        "missing_customer": cleaning["missing_customer_rows"],
        "missing_description_after": cleaning["missing_description_after"],
        "descriptions_recovered": cleaning["descriptions_recovered"],
        "quantity_outliers": cleaning["quantity_outliers"],
        "price_outliers": cleaning["price_outliers"],
        "distinct_customer_keys": cleaning["distinct_customer_keys"],
    }
    if (
        source_rows != cleaning["input_rows"]
        or rows["retained"] != cleaning["retained_rows"]
        or rows["removed"] != cleaning["removed_rows"]
        or rows["quarantined"] != cleaning["quarantined_rows"]
        or raw["raw_duplicates"] != cleaning["duplicate_flags"]
        or raw["raw_missing_customer"] != cleaning["missing_customer_rows"]
        or raw["raw_missing_description"] != cleaning["missing_description_before"]
        or raw["raw_missing_description"] - cleaning["descriptions_recovered"] != cleaning["missing_description_after"]
        or any(observed[key] > reported[key] for key in observed)
        or (cleaning["duplicate_policy"] == "flag" and observed != reported)
        or output["classification_counts"] != cleaning["classification_counts"]
        or sum(output["classification_counts"].values()) != rows["retained"]
        or raw["raw_text_issues"] != next(item["rows_affected"] for item in operations if item["operation_name"] == "text_standardization")
    ):
        raise AuditError("Cleaning counts do not match independently inspected data")
    raw_amount = Decimal(raw["raw_signed_line_amount"])
    processed_amount = Decimal(output["processed_signed_line_amount"])
    rejected_amount = Decimal(output["quarantined_signed_line_amount"])
    removed_amount = Decimal(raw["removed_signed_line_amount"])
    difference = reconcile_finances(raw_amount, processed_amount, removed_amount, rejected_amount)
    if Decimal(raw["processed_signed_line_amount"]) != processed_amount or Decimal(raw["quarantined_signed_line_amount"]) != rejected_amount or str(processed_amount) != cleaning["retained_line_amount_total"]:
        raise AuditError("Output amounts do not match original source rows")
    valid_rows = source_rows - raw["raw_invalid_essential"]
    flag_total = raw_amount - rejected_amount
    remove_total = flag_total - Decimal(raw["valid_duplicate_signed_line_amount"])
    if (comparison["flag"]["rows"] != valid_rows or Decimal(comparison["flag"]["signed_line_amount_total"]) != flag_total or comparison["remove"]["rows"] != valid_rows - raw["raw_duplicates"] + output["quarantined_is_exact_duplicate"] or Decimal(comparison["remove"]["signed_line_amount_total"]) != remove_total or Decimal(comparison["difference_signed_line_amount"]) != flag_total - remove_total):
        raise AuditError("Duplicate policy financial comparison is inconsistent")
    indicators = calculate_indicators(raw, output, rows)
    comparisons = _comparison_rows(raw, output, rows, cleaning)
    cleaned_profile = {
        "audit_run_id": None, "cleaning_run_id": cleaning["cleaning_run_id"],
        "processed_sha256": processed_sha, "record_count": rows["retained"],
        "column_count": output["column_count"], "logical_types": output["logical_types"],
        "missing_descriptions": output["processed_missing_description"],
        "missing_customer_identifiers": output["processed_missing_customer"],
        "distinct_pseudonymous_customers": output["distinct_processed_customer_keys"],
        "original_exact_duplicate_flags": output["processed_is_exact_duplicate"],
        "quantity_outlier_flags": output["processed_is_quantity_outlier"],
        "price_outlier_flags": output["processed_is_price_outlier"],
        "transaction_classification_counts": output["classification_counts"],
        "invalid_essential_field_rows": 0,
        "unique_lineage_identifiers": output["unique_lineage_ids"],
        "signed_line_amount_total": str(processed_amount),
        "remaining_quality_concerns": ["Unresolved blank descriptions", "Missing customer identifiers intentionally retained", "Exact source repeats retained and flagged", "IQR outliers retained and flagged", "Candidate event labels are not confirmed business outcomes"],
    }
    summary = {
        "audit_run_id": uuid4().hex, "cleaning_run_id": cleaning["cleaning_run_id"],
        "audit_timestamp_utc": datetime.now(UTC).isoformat(),
        "source_sha256": source_sha, "processed_sha256": processed_sha,
        "rejected_sha256": rejected_sha,
        "cleaning_configuration": cleaning["cleaning_configuration"],
        "duplicate_policy": cleaning["duplicate_policy"],
        "row_reconciliation": {"raw": source_rows, **rows, "passed": True},
        "retention_percentage": indicators["data_retention"]["percentage"],
        "unique_affected_record_count": None,
        "unique_affected_record_count_note": "Not derivable by summing overlapping aggregate operation counts; lineage and derived fields touch all rows.",
        "operation_count": len(operations),
        "transformation_level_counts": {item["operation_name"]: {key: item[key] for key in ("rows_affected", "rows_modified", "rows_flagged", "rows_removed", "rows_quarantined")} for item in operations},
        "missing_values": {"descriptions_before": raw["raw_missing_description"], "descriptions_after": output["processed_missing_description"], "descriptions_recovered": cleaning["descriptions_recovered"], "missing_customer_after": output["processed_missing_customer"]},
        "outlier_statistics": {"quantity": output["processed_is_quantity_outlier"], "price": output["processed_is_price_outlier"]},
        "transaction_classification_counts": output["classification_counts"],
        "financial_reconciliation": {"raw_valid_signed_line_amount": str(raw_amount), "processed_signed_line_amount": str(processed_amount), "removed_signed_line_amount": str(removed_amount), "quarantined_signed_line_amount": str(rejected_amount), "difference": str(difference), "raw_malformed_monetary_rows": raw["raw_malformed_monetary_rows"]},
        "duplicate_policy_comparison": comparison,
        "quality_indicators": indicators,
        "text_quality": {"raw_rows_requiring_normalization": raw["raw_text_issues"], "processed_rows_requiring_normalization": output["processed_text_issues"]},
        "privacy": {"distinct_pseudonymous_customers": output["distinct_processed_customer_keys"], "original_customer_id_column_absent": True},
        "processed_column_count": output["column_count"],
        "validation_results": {"source_checksums_match": True, "output_checksums_match_cleaning_run": True, "lineage_unique": True, "source_positions_reconciled": True, "raw_invalid_dates": raw["raw_invalid_date"], "raw_invalid_numeric_rows": raw["raw_invalid_numeric"], "raw_invalid_essential_rows": raw["raw_invalid_essential"]},
        "cleaning_execution_duration_seconds": cleaning["execution_duration_seconds"],
        "audit_execution_duration_seconds": None,
        "remaining_limitations": ["Source workbook provenance cannot be independently confirmed without a publisher checksum.", "Exact repeated source rows may be legitimate transactions.", "Description recovery depends on a conservative observed mapping and may not establish historical truth.", "Missing customer IDs and IQR outliers are intentionally retained.", "HMAC pseudonymization does not guarantee anonymity.", "Signed line amount is not final revenue."],
        "overall_audit_status": "passed",
    }
    cleaned_profile["audit_run_id"] = summary["audit_run_id"]
    summary["audit_execution_duration_seconds"] = round(time.perf_counter() - started, 3)
    content = {
        "cleaning_log.csv": _csv_content(LOG_COLUMNS, operations),
        "cleaned_profile.json": json.dumps(cleaned_profile, indent=2, ensure_ascii=False) + "\n",
        "before_after_comparison.csv": _csv_content(("metric", "raw_value", "processed_value", "absolute_change", "percentage_change", "denominator", "metric_definition", "interpretation"), comparisons),
        "cleaning_summary.json": json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        "data_quality_report.md": _markdown(summary, comparisons),
    }
    _publish_reports(report_dir, content)
    return summary
