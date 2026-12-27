"""Validate the audited processed CSV before any database write."""

import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from datarefine.acquisition import sha256_file
from datarefine.cleaning.date_standardization import parse_invoice_date
from datarefine.cleaning.duplicates import source_line_id
from datarefine.cleaning.pipeline import PROCESSED_COLUMNS
from datarefine.config import Settings

HEX64 = re.compile(r"[0-9a-f]{64}\Z")
HEX32 = re.compile(r"[0-9a-f]{32}\Z")
MONEY_QUANTUM = Decimal("0.001")
TRANSACTION_TYPES = {
    "sale_candidate", "cancellation_candidate",
    "non_cancellation_negative_quantity", "zero_price_event",
    "negative_price_adjustment", "zero_quantity_event", "ambiguous_event",
}
FLAGS = (
    "missing_customer", "missing_description", "description_imputed",
    "is_placeholder_description", "is_exact_duplicate",
    "has_cancellation_prefix", "has_negative_quantity", "has_zero_quantity",
    "has_zero_price", "has_negative_price", "is_quantity_outlier",
    "is_price_outlier", "is_administrative_candidate",
)


class LoadValidationError(ValueError):
    """A sanitized processed-data or audit-integrity failure."""


@dataclass(frozen=True)
class ValidatedInput:
    """Aggregate expectations derived independently from the processed CSV."""

    path: Path
    source_sha256: str
    processed_sha256: str
    cleaning_run_id: str
    audit_run_id: str
    duplicate_policy: str
    raw_rows: int
    rows: int
    removed_rows: int
    rejected_rows: int
    customer_count: int
    product_count: int
    invoice_count: int
    flag_counts: dict[str, int]
    classification_counts: dict[str, int]
    signed_total: Decimal
    positive_total: Decimal
    negative_total: Decimal
    zero_amount_rows: int
    by_classification: dict[str, Decimal]
    by_country: dict[str, Decimal]
    by_year: dict[int, Decimal]


def _document(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise LoadValidationError("Required audit metadata is unreadable") from None
    if not isinstance(value, dict):
        raise LoadValidationError("Required audit metadata is invalid")
    return value


def _approved_file(path: Path, directory: Path) -> Path:
    if (path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())
            or directory.is_symlink() or (hasattr(directory, "is_junction") and directory.is_junction())):
        raise LoadValidationError("Processed dataset path uses an unsupported link")
    resolved = path.resolve(strict=False)
    if not resolved.is_relative_to(directory.resolve()) or not resolved.is_file():
        raise LoadValidationError("Processed dataset path is missing or outside its approved directory")
    return resolved


def _money(value: str) -> Decimal:
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise LoadValidationError("Processed monetary value is invalid") from None
    if not amount.is_finite() or amount != amount.quantize(MONEY_QUANTUM):
        raise LoadValidationError("Processed monetary value exceeds NUMERIC(18,3) scale")
    if len(str(abs(int(amount)))) > 15:
        raise LoadValidationError("Processed monetary value exceeds NUMERIC(18,3) precision")
    return amount


def validate_for_loading(settings: Settings) -> ValidatedInput:
    """Check source/audit identity, schema, lineage, semantics, and exact totals."""

    quality = settings.reports_dir / "quality"
    metadata = _document(quality / "dataset_metadata.json")
    cleaning = _document(quality / "cleaning_operations.json")
    audit = _document(quality / "cleaning_summary.json")
    profile = _document(quality / "cleaned_profile.json")
    path = _approved_file(settings.processed_dir / "cleaned_retail.csv", settings.processed_dir)
    source = _approved_file(settings.raw_dir / metadata["generated_csv_filename"], settings.raw_dir)
    checksum = sha256_file(path)
    source_sha = sha256_file(source)
    if (
        audit.get("overall_audit_status") != "passed"
        or checksum != audit.get("processed_sha256")
        or checksum != cleaning.get("processed_sha256")
        or checksum != profile.get("processed_sha256")
        or source_sha != audit.get("source_sha256")
        or source_sha != cleaning.get("source_sha256")
        or source_sha != metadata.get("generated_csv_sha256")
        or cleaning.get("cleaning_run_id") != audit.get("cleaning_run_id")
        or cleaning.get("cleaning_run_id") != profile.get("cleaning_run_id")
        or audit.get("audit_run_id") != profile.get("audit_run_id")
        or not HEX32.fullmatch(str(audit.get("audit_run_id", "")))
        or not HEX32.fullmatch(str(cleaning.get("cleaning_run_id", "")))
        or audit.get("duplicate_policy") != cleaning.get("duplicate_policy")
        or audit.get("duplicate_policy") not in {"flag", "remove"}
        or audit.get("row_reconciliation", {}).get("passed") is not True
    ):
        raise LoadValidationError("Processed dataset is stale, unaudited, or not approved")
    raw_rows = audit["row_reconciliation"]["raw"]
    expected_rows = audit["row_reconciliation"]["retained"]
    if (
        raw_rows != metadata["combined_record_count"]
        or raw_rows != cleaning["input_rows"]
        or expected_rows != cleaning["retained_rows"]
        or raw_rows != expected_rows + cleaning["removed_rows"] + cleaning["quarantined_rows"]
    ):
        raise LoadValidationError("Audit row counts are inconsistent")
    positions = bytearray(raw_rows + 1)
    flags: Counter[str] = Counter()
    classifications: Counter[str] = Counter()
    customers: set[str] = set()
    products: dict[str, bool] = {}
    invoices: dict[str, tuple[str, str, bool]] = {}
    by_classification: defaultdict[str, Decimal] = defaultdict(Decimal)
    by_country: defaultdict[str, Decimal] = defaultdict(Decimal)
    by_year: defaultdict[int, Decimal] = defaultdict(Decimal)
    signed = positive = negative = Decimal(0)
    zero_amount_rows = 0
    count = 0
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle, strict=True)
            if tuple(reader.fieldnames or ()) != PROCESSED_COLUMNS:
                raise LoadValidationError("Processed CSV schema is invalid")
            for row in reader:
                count += 1
                if None in row or any(value is None for value in row.values()):
                    raise LoadValidationError("Processed CSV row width is invalid")
                try:
                    position = int(row["source_row_number"])
                    quantity = int(row["quantity"])
                except ValueError:
                    raise LoadValidationError("Processed source position or quantity is invalid") from None
                if not 1 <= position <= raw_rows or positions[position]:
                    raise LoadValidationError("Processed source positions overlap or exceed source bounds")
                if not -(2**31) <= quantity < 2**31:
                    raise LoadValidationError("Processed quantity exceeds INTEGER range")
                positions[position] = 1
                if row["transaction_line_id"] != source_line_id(source_sha, position):
                    raise LoadValidationError("Processed transaction-line lineage is invalid")
                if not all(row[field] for field in ("invoice_number", "stock_code", "invoice_date", "unit_price", "country", "line_amount")):
                    raise LoadValidationError("Processed essential field is blank")
                if parse_invoice_date(row["invoice_date"]) != row["invoice_date"]:
                    raise LoadValidationError("Processed invoice timestamp is invalid")
                price = _money(row["unit_price"])
                amount = _money(row["line_amount"])
                if amount != quantity * price:
                    raise LoadValidationError("Processed line amount is inconsistent")
                for flag in FLAGS:
                    if row[flag] not in {"true", "false"}:
                        raise LoadValidationError("Processed quality flag is invalid")
                    flags[flag] += row[flag] == "true"
                customer_key = row["customer_key"]
                if (not customer_key) != (row["missing_customer"] == "true") or (customer_key and not HEX64.fullmatch(customer_key)):
                    raise LoadValidationError("Processed customer pseudonym is invalid")
                if customer_key:
                    customers.add(customer_key)
                if (not row["description"]) != (row["missing_description"] == "true"):
                    raise LoadValidationError("Processed description flag is invalid")
                if row["description_imputed"] == "true" and not row["description"]:
                    raise LoadValidationError("Processed imputation flag is invalid")
                if (quantity < 0) != (row["has_negative_quantity"] == "true") or (quantity == 0) != (row["has_zero_quantity"] == "true") or (price == 0) != (row["has_zero_price"] == "true") or (price < 0) != (row["has_negative_price"] == "true"):
                    raise LoadValidationError("Processed sign flags are inconsistent")
                if (row["invoice_number"].startswith("C")) != (row["has_cancellation_prefix"] == "true"):
                    raise LoadValidationError("Processed cancellation flag is inconsistent")
                if row["transaction_type"] not in TRANSACTION_TYPES:
                    raise LoadValidationError("Processed transaction classification is invalid")
                classifications[row["transaction_type"]] += 1
                admin = row["is_administrative_candidate"] == "true"
                stock = row["stock_code"]
                if stock in products and products[stock] != admin:
                    raise LoadValidationError("Product administrative flags conflict")
                products[stock] = admin
                invoice = row["invoice_number"]
                attributes = (customer_key, row["country"], row["has_cancellation_prefix"] == "true")
                if invoice in invoices and invoices[invoice] != attributes:
                    raise LoadValidationError("Invoice-level attributes conflict")
                invoices[invoice] = attributes
                signed += amount
                if amount > 0:
                    positive += amount
                elif amount < 0:
                    negative += amount
                else:
                    zero_amount_rows += 1
                by_classification[row["transaction_type"]] += amount
                by_country[row["country"]] += amount
                by_year[int(row["invoice_date"][:4])] += amount
    except (UnicodeError, csv.Error):
        raise LoadValidationError("Processed CSV encoding or structure is invalid") from None
    if (
        count != expected_rows
        or count != profile["record_count"]
        or flags["is_exact_duplicate"] != profile["original_exact_duplicate_flags"]
        or flags["missing_customer"] != profile["missing_customer_identifiers"]
        or flags["missing_description"] != profile["missing_descriptions"]
        or flags["is_quantity_outlier"] != profile["quantity_outlier_flags"]
        or flags["is_price_outlier"] != profile["price_outlier_flags"]
        or dict(classifications) != profile["transaction_classification_counts"]
        or len(customers) != profile["distinct_pseudonymous_customers"]
        or signed != Decimal(audit["financial_reconciliation"]["processed_signed_line_amount"])
    ):
        raise LoadValidationError("Processed CSV does not reconcile with its approved audit")
    return ValidatedInput(
        path, source_sha, checksum, cleaning["cleaning_run_id"],
        audit["audit_run_id"], cleaning["duplicate_policy"], raw_rows,
        count, cleaning["removed_rows"], cleaning["quarantined_rows"],
        len(customers), len(products), len(invoices), dict(flags),
        dict(classifications), signed, positive, negative, zero_amount_rows,
        dict(by_classification), dict(by_country), dict(by_year),
    )
