"""Streaming, auditable cleaning of Online Retail II transaction lines."""

import csv
import json
import os
import shutil
import sqlite3
import tempfile
import time
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from datarefine.acquisition import sha256_file
from datarefine.cleaning.business_rules import classify_transaction
from datarefine.cleaning.date_standardization import parse_invoice_date
from datarefine.cleaning.duplicates import exact_row_value, source_line_id
from datarefine.cleaning.missing_values import (
    recover_description,
    reliable_description_map,
)
from datarefine.cleaning.models import CleaningOptions, OperationAudit
from datarefine.cleaning.numeric_validation import (
    line_amount,
    parse_price,
    parse_quantity,
)
from datarefine.cleaning.outliers import IQRBounds, bounds_from_quartiles, is_outlier
from datarefine.cleaning.privacy import customer_key
from datarefine.cleaning.text_standardization import (
    is_administrative_candidate,
    is_placeholder,
    normalize_country,
    normalize_description,
    normalize_invoice,
    normalize_stock_code,
)
from datarefine.config import Settings
from datarefine.validation import EXPECTED_COLUMNS, validate_csv_file

PROCESSED_COLUMNS = (
    "transaction_line_id", "source_row_number", "invoice_number", "stock_code",
    "description", "quantity", "invoice_date", "unit_price", "customer_key",
    "country", "line_amount", "transaction_type", "missing_customer",
    "missing_description", "description_imputed", "is_placeholder_description",
    "is_exact_duplicate", "has_cancellation_prefix", "has_negative_quantity",
    "has_zero_quantity", "has_zero_price", "has_negative_price",
    "is_quantity_outlier", "is_price_outlier", "is_administrative_candidate",
)
REJECTED_COLUMNS = PROCESSED_COLUMNS + ("quarantine_reason",)


class CleaningError(RuntimeError):
    """A sanitized pipeline failure without source record contents."""


def _publish_pair(processed_temp: Path, processed_path: Path, rejected_temp: Path, rejected_path: Path) -> None:
    """Restore the prior pair if either approved output replacement fails."""

    pairs = ((processed_temp, processed_path), (rejected_temp, rejected_path))
    if any(target.is_symlink() for _, target in pairs):
        raise CleaningError("Cleaning output path is invalid")
    with tempfile.TemporaryDirectory(prefix=".cleaning-backup-", dir=processed_path.parent) as temporary:
        backup = Path(temporary)
        previous: list[Path | None] = []
        for index, (_, target) in enumerate(pairs):
            prior = backup / str(index) if target.exists() else None
            if prior is not None:
                shutil.copy2(target, prior)
            previous.append(prior)
        completed: list[int] = []
        try:
            for index, (source, target) in enumerate(pairs):
                os.replace(source, target)
                completed.append(index)
        except OSError as exc:
            for index in reversed(completed):
                target = pairs[index][1]
                prior = previous[index]
                if prior is None:
                    target.unlink(missing_ok=True)
                else:
                    os.replace(prior, target)
            raise CleaningError("Cleaning output publication failed") from exc


@dataclass(frozen=True)
class CleaningResult:
    """Reconciled execution totals and aggregate audit records."""

    input_rows: int
    retained_rows: int
    quarantined_rows: int
    removed_rows: int
    duplicate_flags: int
    flag_valid_rows: int
    remove_valid_rows: int
    missing_customer_rows: int
    missing_description_before: int
    missing_description_after: int
    descriptions_recovered: int
    distinct_customer_keys: int
    classification_counts: dict[str, int]
    text_changed_rows: dict[str, int]
    quantity_outliers: int
    price_outliers: int
    flag_total: Decimal
    remove_total: Decimal
    retained_total: Decimal
    duration_seconds: float
    operations: list[OperationAudit]
    processed_path: Path
    rejected_path: Path
    source_sha256: str


def _bool(value: bool) -> str:
    return "true" if value else "false"


def _new_audits() -> dict[str, OperationAudit]:
    """Create a stable set of operations for downstream audit consumption."""

    details = (
        ("source_validation", "all source columns", "unverified source", "Validate CSV schema, size, count, and SHA-256", "Prevent processing a changed or malformed input"),
        ("description_mapping", "StockCode / Description", "blank descriptions", "Build single-description product-code map", "Avoid ambiguous or administrative fills"),
        ("lineage", "transaction_line_id / source_row_number", "missing source line key", "Hash verified source SHA-256 and 1-based row number", "Keep distinct, repeatable source lineage"),
        ("exact_duplicates", "all eight source columns", "exact repeated rows", "Compare original row fields before transformation", "Normalized fields can collapse distinct raw rows"),
        ("essential_validation", "Invoice / StockCode / InvoiceDate / Quantity / Price / Country", "missing or invalid essential values", "Quarantine unrecoverable rows", "Prevent invalid essential data entering processed output"),
        ("text_standardization", "Invoice / StockCode / Description / Country", "text whitespace or cancellation marker", "Trim conservative fields and collapse description whitespace", "Provide idempotent analytical text"),
        ("date_standardization", "InvoiceDate", "unparseable date", "Accept explicit ISO date-time formats without timezone conversion", "Preserve source transaction time"),
        ("description_recovery", "Description", "blank description", "Fill only from reliable single-description product-code mapping", "Retain unresolved values as null"),
        ("numeric_validation", "Quantity / Price / line_amount", "nonfinite or nonintegral numeric values", "Validate with Decimal and calculate exact signed amount", "Avoid silent rounding or invalid arithmetic"),
        ("business_classification", "transaction_type / flags", "uncertain event meaning", "Apply documented conservative precedence and independent flags", "Separate signals without asserting confirmed sales or returns"),
        ("outlier_flagging", "Quantity / Price", "IQR extremes", "Flag full-source IQR outliers without modifying values", "Retain potential bulk orders and adjustments"),
        ("customer_pseudonymization", "Customer ID / customer_key", "direct customer identifier", "HMAC-SHA256 nonblank IDs; omit original field", "Reduce exposure in processed and rejected outputs"),
        ("duplicate_policy", "is_exact_duplicate", "exact repeated rows", "Apply flag, remove, or error policy", "Make exclusion explicit and reviewable"),
        ("output_validation", "processed / rejected outputs", "partial or inconsistent output", "Validate schema, privacy, counts, and totals before publish", "Prevent silent record loss"),
    )
    return {
        name: OperationAudit(name, column, issue, rule, justification)
        for name, column, issue, rule, justification in details
    }


def _bounds(profile: dict[str, object], multiplier: float) -> tuple[IQRBounds, IQRBounds]:
    """Derive thresholds from the verified raw profile's full population quartiles."""

    numeric = profile["extended"]["numeric_descriptive"]
    return tuple(
        bounds_from_quartiles(
            float(numeric[column]["quartiles"]["q1"]),
            float(numeric[column]["quartiles"]["q3"]),
            multiplier,
        )
        for column in ("Quantity", "Price")
    )


def _validate_output(path: Path, columns: tuple[str, ...]) -> tuple[int, Decimal]:
    """Independently read a complete output and sum its exact line amounts."""

    count = 0
    total = Decimal(0)
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != columns or "Customer ID" in reader.fieldnames:
            raise CleaningError("Output schema is invalid")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise CleaningError("Output row width is invalid")
            count += 1
            if row["line_amount"]:
                total += Decimal(row["line_amount"])
    return count, total


def run_cleaning(
    settings: Settings,
    options: CleaningOptions,
    hmac_key: bytes,
) -> CleaningResult:
    """Run two bounded CSV passes, then atomically publish privacy-safe outputs."""

    started = time.perf_counter()
    if len(hmac_key) < 32:
        raise CleaningError("HMAC key is unavailable or invalid")
    metadata_path = settings.reports_dir / "quality" / "dataset_metadata.json"
    profile_path = settings.reports_dir / "quality" / "quality_profile.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    source = settings.raw_dir / metadata["generated_csv_filename"]
    audits = _new_audits()
    check_started = time.perf_counter()
    source_rows = validate_csv_file(
        source, settings.raw_dir, settings.max_input_file_size_bytes
    )
    source_hash = sha256_file(source)
    if (
        source_hash != metadata["generated_csv_sha256"]
        or source_hash != profile["source_sha256"]
        or source_rows != metadata["combined_record_count"]
        or source_rows != profile["row_count"]
    ):
        raise CleaningError("Source does not reconcile with verified metadata")
    audits["source_validation"].execution_duration_seconds = time.perf_counter() - check_started
    map_started = time.perf_counter()
    description_map = reliable_description_map(source)
    audits["description_mapping"].execution_duration_seconds = time.perf_counter() - map_started
    audits["description_mapping"].detail_counts["reliable_product_codes"] = len(description_map)
    quantity_bounds, price_bounds = _bounds(profile, options.iqr_multiplier)
    audits["outlier_flagging"].thresholds = {
        "multiplier": options.iqr_multiplier,
        "quantity_lower": quantity_bounds.lower,
        "quantity_upper": quantity_bounds.upper,
        "price_lower": price_bounds.lower,
        "price_upper": price_bounds.upper,
    }

    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    settings.rejected_dir.mkdir(parents=True, exist_ok=True)
    processed_path = settings.processed_dir / "cleaned_retail.csv"
    rejected_path = settings.rejected_dir / "quarantined_retail.csv"
    processed_temp: Path | None = None
    rejected_temp: Path | None = None
    retained = quarantined = removed = duplicate_flags = 0
    flag_valid_rows = remove_valid_rows = any_outlier_flags = 0
    outlier_signs: Counter[str] = Counter()
    missing_customer = missing_description_before = missing_description_after = descriptions_recovered = 0
    quantity_outliers = price_outliers = 0
    classifications: Counter[str] = Counter()
    text_changes: Counter[str] = Counter()
    customer_keys: set[str] = set()
    flag_total = remove_total = retained_total = Decimal(0)
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=settings.processed_dir, prefix=".cleaned-", suffix=".csv", delete=False) as processed_handle, tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=settings.rejected_dir, prefix=".quarantined-", suffix=".csv", delete=False) as rejected_handle, tempfile.TemporaryDirectory(prefix=".cleaning-index-", dir=settings.raw_dir) as duplicate_dir, closing(sqlite3.connect(Path(duplicate_dir) / "duplicates.sqlite3")) as connection, source.open("r", encoding="utf-8", newline="") as source_handle:
            processed_temp = Path(processed_handle.name)
            rejected_temp = Path(rejected_handle.name)
            writer = csv.DictWriter(processed_handle, fieldnames=PROCESSED_COLUMNS)
            reject_writer = csv.DictWriter(rejected_handle, fieldnames=REJECTED_COLUMNS)
            writer.writeheader()
            reject_writer.writeheader()
            connection.execute("CREATE TABLE seen (row_text TEXT PRIMARY KEY) WITHOUT ROWID")
            reader = csv.reader(source_handle)
            if tuple(next(reader)) != EXPECTED_COLUMNS:
                raise CleaningError("Source columns changed during cleaning")
            for row_number, row in enumerate(reader, start=1):
                if len(row) != len(EXPECTED_COLUMNS):
                    raise CleaningError("Source row width changed during cleaning")
                step_started = time.perf_counter()
                line_id = source_line_id(source_hash, row_number)
                audits["lineage"].execution_duration_seconds += time.perf_counter() - step_started
                step_started = time.perf_counter()
                payload = exact_row_value(row)
                before = connection.total_changes
                connection.execute("INSERT OR IGNORE INTO seen VALUES (?)", (payload,))
                duplicate = connection.total_changes == before
                audits["exact_duplicates"].execution_duration_seconds += time.perf_counter() - step_started
                duplicate_flags += int(duplicate)
                if duplicate and options.duplicate_policy == "error":
                    raise CleaningError("Exact duplicate detected under error policy")
                invoice, stock, description, quantity_text, date_text, price_text, customer, country = row
                step_started = time.perf_counter()
                normalized_invoice = normalize_invoice(invoice)
                normalized_stock = normalize_stock_code(stock)
                normalized_description = normalize_description(description)
                normalized_country = normalize_country(country)
                for field, original, changed in (
                    ("Invoice", invoice, normalized_invoice),
                    ("StockCode", stock, normalized_stock),
                    ("Description", description, normalized_description),
                    ("Country", country, normalized_country),
                ):
                    if original != changed:
                        text_changes[field] += 1
                if any(a != b for a, b in ((invoice, normalized_invoice), (stock, normalized_stock), (description, normalized_description), (country, normalized_country))):
                    audits["text_standardization"].rows_affected += 1
                audits["text_standardization"].execution_duration_seconds += time.perf_counter() - step_started
                step_started = time.perf_counter()
                parsed_date = parse_invoice_date(date_text)
                audits["date_standardization"].execution_duration_seconds += time.perf_counter() - step_started
                if parsed_date is not None and parsed_date != date_text:
                    audits["date_standardization"].rows_affected += 1
                step_started = time.perf_counter()
                quantity_value = parse_quantity(quantity_text)
                price_value = parse_price(price_text)
                audits["numeric_validation"].execution_duration_seconds += time.perf_counter() - step_started
                missing_customer += int(customer == "")
                missing_description_before += int(normalized_description == "")
                step_started = time.perf_counter()
                recovered, imputed = recover_description(normalized_stock, normalized_description, description_map)
                audits["description_recovery"].execution_duration_seconds += time.perf_counter() - step_started
                descriptions_recovered += int(imputed)
                missing_description_after += int(recovered == "")
                step_started = time.perf_counter()
                pseudonym = customer_key(customer, hmac_key)
                audits["customer_pseudonymization"].execution_duration_seconds += time.perf_counter() - step_started
                if pseudonym is not None:
                    customer_keys.add(pseudonym)
                step_started = time.perf_counter()
                reason = []
                if not normalized_invoice:
                    reason.append("missing_invoice")
                if not normalized_stock:
                    reason.append("missing_stock_code")
                if not normalized_country:
                    reason.append("missing_country")
                if parsed_date is None:
                    reason.append("invalid_invoice_date")
                if quantity_value is None:
                    reason.append("invalid_quantity")
                if price_value is None:
                    reason.append("invalid_price")
                audits["essential_validation"].execution_duration_seconds += time.perf_counter() - step_started
                step_started = time.perf_counter()
                administrative = is_administrative_candidate(normalized_stock)
                negative_quantity = quantity_value is not None and quantity_value < 0
                zero_quantity = quantity_value == 0
                zero_price = price_value == 0
                negative_price = price_value is not None and price_value < 0
                event = classify_transaction(normalized_invoice, quantity_value, price_value, administrative) if not reason else ""
                audits["business_classification"].execution_duration_seconds += time.perf_counter() - step_started
                step_started = time.perf_counter()
                quantity_outlier = quantity_value is not None and is_outlier(quantity_value, quantity_bounds)
                price_outlier = price_value is not None and is_outlier(float(price_value), price_bounds)
                quantity_outliers += int(quantity_outlier)
                price_outliers += int(price_outlier)
                any_outlier_flags += int(quantity_outlier or price_outlier)
                if quantity_outlier:
                    outlier_signs["quantity_negative" if quantity_value < 0 else "quantity_nonnegative"] += 1
                if price_outlier:
                    outlier_signs["price_negative" if price_value < 0 else "price_nonnegative"] += 1
                audits["outlier_flagging"].execution_duration_seconds += time.perf_counter() - step_started
                step_started = time.perf_counter()
                amount = line_amount(quantity_value, price_value) if quantity_value is not None and price_value is not None else None
                audits["numeric_validation"].execution_duration_seconds += time.perf_counter() - step_started
                record = {
                    "transaction_line_id": line_id,
                    "source_row_number": str(row_number),
                    "invoice_number": normalized_invoice,
                    "stock_code": normalized_stock,
                    "description": recovered,
                    "quantity": str(quantity_value) if quantity_value is not None else "",
                    "invoice_date": parsed_date or "",
                    "unit_price": price_text if price_value is not None else "",
                    "customer_key": pseudonym or "",
                    "country": normalized_country,
                    "line_amount": str(amount) if amount is not None else "",
                    "transaction_type": event,
                    "missing_customer": _bool(customer == ""),
                    "missing_description": _bool(recovered == ""),
                    "description_imputed": _bool(imputed),
                    "is_placeholder_description": _bool(is_placeholder(recovered)),
                    "is_exact_duplicate": _bool(duplicate),
                    "has_cancellation_prefix": _bool(normalized_invoice.startswith("C")),
                    "has_negative_quantity": _bool(negative_quantity),
                    "has_zero_quantity": _bool(zero_quantity),
                    "has_zero_price": _bool(zero_price),
                    "has_negative_price": _bool(negative_price),
                    "is_quantity_outlier": _bool(quantity_outlier),
                    "is_price_outlier": _bool(price_outlier),
                    "is_administrative_candidate": _bool(administrative),
                }
                if reason:
                    reject_writer.writerow({**record, "quarantine_reason": "|".join(reason)})
                    quarantined += 1
                    audits["essential_validation"].detail_counts["|".join(reason)] = audits["essential_validation"].detail_counts.get("|".join(reason), 0) + 1
                    continue
                flag_valid_rows += 1
                flag_total += amount
                if not duplicate:
                    remove_valid_rows += 1
                    remove_total += amount
                step_started = time.perf_counter()
                if duplicate and options.duplicate_policy == "remove":
                    removed += 1
                    audits["duplicate_policy"].execution_duration_seconds += time.perf_counter() - step_started
                    continue
                audits["duplicate_policy"].execution_duration_seconds += time.perf_counter() - step_started
                writer.writerow(record)
                retained += 1
                retained_total += amount
                classifications[event] += 1
            connection.commit()
        output_check_started = time.perf_counter()
        processed_count, output_total = _validate_output(processed_temp, PROCESSED_COLUMNS)
        rejected_count, _ = _validate_output(rejected_temp, REJECTED_COLUMNS)
        if (
            processed_count != retained
            or rejected_count != quarantined
            or output_total != retained_total
            or source_rows != retained + quarantined + removed
            or sha256_file(source) != source_hash
        ):
            raise CleaningError("Output reconciliation failed")
        audits["output_validation"].execution_duration_seconds = time.perf_counter() - output_check_started
        _publish_pair(processed_temp, processed_path, rejected_temp, rejected_path)
        processed_temp = None
        rejected_temp = None
    finally:
        if processed_temp is not None:
            processed_temp.unlink(missing_ok=True)
        if rejected_temp is not None:
            rejected_temp.unlink(missing_ok=True)

    for audit in audits.values():
        audit.rows_before = source_rows
        audit.rows_after = source_rows
    audits["exact_duplicates"].rows_flagged = duplicate_flags
    audits["exact_duplicates"].rows_affected = duplicate_flags
    audits["lineage"].rows_affected = source_rows
    audits["essential_validation"].rows_quarantined = quarantined
    audits["essential_validation"].rows_affected = quarantined
    audits["essential_validation"].rows_after = source_rows - quarantined
    audits["text_standardization"].detail_counts = dict(text_changes)
    audits["date_standardization"].rows_quarantined = sum(
        count for reason, count in audits["essential_validation"].detail_counts.items()
        if "invalid_invoice_date" in reason
    )
    audits["description_recovery"].rows_affected = descriptions_recovered
    audits["description_recovery"].detail_counts = {"missing_before": missing_description_before, "missing_after": missing_description_after}
    audits["numeric_validation"].rows_quarantined = sum(count for reason, count in audits["essential_validation"].detail_counts.items() if "invalid_quantity" in reason or "invalid_price" in reason)
    audits["numeric_validation"].rows_affected = source_rows - quarantined
    audits["business_classification"].rows_flagged = sum(count for category, count in classifications.items() if category != "sale_candidate")
    audits["business_classification"].rows_affected = source_rows - quarantined
    audits["business_classification"].detail_counts = dict(classifications)
    audits["outlier_flagging"].rows_flagged = any_outlier_flags
    audits["outlier_flagging"].rows_affected = any_outlier_flags
    audits["outlier_flagging"].detail_counts = {
        "quantity": quantity_outliers,
        "price": price_outliers,
        **dict(outlier_signs),
    }
    audits["customer_pseudonymization"].rows_affected = source_rows - missing_customer
    audits["customer_pseudonymization"].rows_flagged = missing_customer
    audits["duplicate_policy"].rows_removed = removed
    audits["duplicate_policy"].rows_flagged = duplicate_flags if options.duplicate_policy == "flag" else 0
    audits["duplicate_policy"].rows_after = retained + quarantined
    audits["output_validation"].rows_after = retained + quarantined
    audits["output_validation"].detail_counts = {"retained": retained, "quarantined": quarantined, "removed": removed}
    return CleaningResult(
        source_rows, retained, quarantined, removed, duplicate_flags,
        flag_valid_rows, remove_valid_rows, missing_customer,
        missing_description_before, missing_description_after, descriptions_recovered,
        len(customer_keys), dict(classifications), dict(text_changes), quantity_outliers,
        price_outliers, flag_total, remove_total, retained_total,
        time.perf_counter() - started, list(audits.values()), processed_path,
        rejected_path, source_hash,
    )
