"""Transactional, repeatable PostgreSQL loading of an audited processed CSV."""

import hashlib
import json
import logging
import os
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from datarefine.acquisition import sha256_file
from datarefine.config import DatabaseSettings, Settings
from datarefine.currency import CURRENCY_NOTE, sterling
from datarefine.database.connection import DatabaseError, check_connection, transaction
from datarefine.database.load_validation import (
    LoadValidationError,
    ValidatedInput,
    validate_for_loading,
)
from datarefine.database.migrations import EXPECTED_VERSIONS
from datarefine.database.reconciliation import (
    Reconciliation,
    database_storage,
    reconcile_loaded_data,
)
from datarefine.database.staging import (
    copy_to_temporary_stage,
    load_customers,
    load_invoices,
    load_products,
    load_transaction_items,
    validate_dimension_relationships,
    validate_stage,
)

LOCK_KEY = int.from_bytes(hashlib.sha256(b"datarefine:database-load").digest()[:8], "big", signed=True)
LOGGER = logging.getLogger(__name__)


class ConcurrentLoadError(DatabaseError):
    """Another writer currently holds the DataRefine load lock."""


@dataclass(frozen=True)
class LoadResult:
    """One committed or safely skipped loading attempt."""

    outcome: str
    run_id: str
    input: ValidatedInput
    reconciliation: Reconciliation
    durations: dict[str, float]
    storage: dict[str, int]
    report_paths: tuple[Path, ...]


def _verify_migrations(settings: DatabaseSettings, root: Path) -> None:
    """Check the applied schema revision without applying any migration."""

    with transaction(settings, "migration") as connection:  # noqa: SIM117
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT version, checksum_sha256 FROM datarefine.schema_migrations "
                "ORDER BY version"
            )
            recorded = cursor.fetchall()
    if tuple(version for version, _ in recorded) != EXPECTED_VERSIONS:
        raise DatabaseError("Required database schema version is not applied")
    for version, checksum in recorded:
        path = root / "sql" / "migrations" / version
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
            raise DatabaseError("Applied database migration was modified")


def _completed_load(connection, expected: ValidatedInput) -> str | None:
    """Return an identical completed run or refuse an unrelated loaded dataset."""

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT run_id, source_checksum, processed_checksum, duplicate_policy "
            "FROM datarefine.pipeline_runs WHERE status = 'completed' "
            "ORDER BY completed_at"
        )
        completed = cursor.fetchall()
        if len(completed) > 1:
            raise DatabaseError("Multiple completed loads require an explicit policy")
        if completed:
            run_id, source, processed, policy = completed[0]
            if (source, processed, policy) != (
                expected.source_sha256, expected.processed_sha256,
                expected.duplicate_policy,
            ):
                raise DatabaseError("A different dataset is already loaded")
            return run_id
        cursor.execute(
            "SELECT (SELECT COUNT(*) FROM datarefine.customers) + "
            "(SELECT COUNT(*) FROM datarefine.products) + "
            "(SELECT COUNT(*) FROM datarefine.invoices) + "
            "(SELECT COUNT(*) FROM datarefine.transaction_items)"
        )
        if cursor.fetchone()[0]:
            raise DatabaseError("Application tables contain untracked data")
    return None


def _record_failed_run(
    settings: DatabaseSettings, expected: ValidatedInput, run_id: str,
    started_at: datetime, error_type: str,
) -> None:
    """Record only a sanitized failure after the data transaction rolls back."""

    with transaction(settings, "writer") as connection:  # noqa: SIM117
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO datarefine.pipeline_runs "
                "(run_id, source_checksum, processed_checksum, audit_run_id, "
                "duplicate_policy, started_at, completed_at, status, "
                "input_row_count, error_summary) "
                "VALUES (%s, %s, %s, %s, %s, %s, now(), 'failed', %s, %s)",
                (run_id, expected.source_sha256, expected.processed_sha256,
                 expected.audit_run_id, expected.duplicate_policy, started_at,
                 expected.raw_rows, error_type),
            )


def _serialize_financial(values: dict) -> dict[str, str]:
    return {str(key): str(value) for key, value in sorted(values.items())}


def financial_paragraph(reconciliation: dict) -> str:
    """Format the signed bridge from validated load evidence."""
    actual = reconciliation["database_financial"]
    expected = reconciliation["expected_financial"]
    return (
        f"Processed and database signed line amounts: {sterling(expected['signed'])} "
        f"and {sterling(actual['signed'])}; difference {sterling(reconciliation['financial_difference'])}. "
        f"Positive amount: {sterling(actual['positive'])}; negative amount: {sterling(actual['negative'])}; "
        f"zero-amount lines: {actual['zero_amount_rows']}."
    )


def _report_documents(
    outcome: str, run_id: str, expected: ValidatedInput,
    actual: Reconciliation, durations: dict[str, float], storage: dict[str, int],
    previous: dict | None = None,
) -> dict[str, str]:
    """Build aggregate-only reports from independently measured values."""

    expected_financial = {
        "signed": str(expected.signed_total),
        "positive": str(expected.positive_total),
        "negative": str(expected.negative_total),
        "zero_amount_rows": expected.zero_amount_rows,
        "by_classification": _serialize_financial(expected.by_classification),
        "by_country": _serialize_financial(expected.by_country),
        "by_year": _serialize_financial(expected.by_year),
    }
    observed_financial = {
        "signed": str(actual.signed_total),
        "positive": str(actual.positive_total),
        "negative": str(actual.negative_total),
        "zero_amount_rows": actual.zero_amount_rows,
        "by_classification": _serialize_financial(actual.by_classification),
        "by_country": _serialize_financial(actual.by_country),
        "by_year": _serialize_financial(actual.by_year),
    }
    reconciliation = {
        "run_id": run_id,
        "audit_run_id": expected.audit_run_id,
        "source_sha256": expected.source_sha256,
        "processed_sha256": expected.processed_sha256,
        "schema_version": EXPECTED_VERSIONS[-1],
        "expected_rows": expected.rows,
        "database_rows": actual.table_counts["transaction_items"],
        "expected_dimensions": {
            "customers": expected.customer_count,
            "products": expected.product_count,
            "invoices": expected.invoice_count,
        },
        "database_table_counts": actual.table_counts,
        "expected_quality_flags": expected.flag_counts,
        "database_quality_flags": actual.flag_counts,
        "expected_classification_counts": expected.classification_counts,
        "database_classification_counts": actual.classification_counts,
        "expected_financial": expected_financial,
        "database_financial": observed_financial,
        "financial_difference": str(actual.signed_total - expected.signed_total),
        "full_field_fidelity_mismatches": actual.fidelity_mismatch_rows,
        "status": "passed",
    }
    summary = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "outcome": outcome,
        "run_id": run_id,
        "cleaning_run_id": expected.cleaning_run_id,
        "audit_run_id": expected.audit_run_id,
        "source_sha256": expected.source_sha256,
        "processed_sha256": expected.processed_sha256,
        "duplicate_policy": expected.duplicate_policy,
        "schema_version": EXPECTED_VERSIONS[-1],
        "input_record_count": expected.raw_rows,
        "processed_record_count": expected.rows,
        "loaded_record_count": actual.table_counts["transaction_items"],
        "removed_record_count": expected.removed_rows,
        "rejected_record_count": expected.rejected_rows,
        "dimension_counts": {
            "customers": actual.table_counts["customers"],
            "products": actual.table_counts["products"],
            "invoices": actual.table_counts["invoices"],
        },
        "quality_flag_counts": actual.flag_counts,
        "classification_counts": actual.classification_counts,
        "financial_reconciliation": {
            "processed_signed_line_amount": str(expected.signed_total),
            "database_signed_line_amount": str(actual.signed_total),
            "difference": str(actual.signed_total - expected.signed_total),
        },
        "performance_seconds": durations,
        "records_per_second": round(expected.rows / durations["total"], 2) if outcome == "loaded" and durations["total"] else None,
        "storage_bytes": storage,
        "validation": {
            "audited_input": True,
            "row_reconciliation": True,
            "financial_reconciliation": True,
            "full_field_fidelity": actual.fidelity_mismatch_rows == 0,
            "idempotent_skip": outcome == "already_loaded",
        },
        "remaining_limitations": [
            "Signed line amount is not final revenue.",
            "Product reference descriptions are null for conflicting or missing evidence.",
            "A changed processed dataset requires an explicit replacement or incremental policy.",
        ],
    }
    if outcome == "already_loaded" and previous:
        initial = previous.get("initial_load", previous)
        if (
            initial.get("run_id") == run_id
            and initial.get("processed_sha256") == expected.processed_sha256
            and initial.get("performance_seconds")
        ):
            summary["initial_load"] = {
                "run_id": run_id,
                "processed_sha256": expected.processed_sha256,
                "performance_seconds": initial["performance_seconds"],
                "records_per_second": initial.get("records_per_second"),
                "storage_bytes": initial.get("storage_bytes"),
            }
    report = [
        "# DataRefine Database Load Report", "",
        f"**Outcome:** {outcome}. Run `{run_id}` loaded or verified {expected.rows:,} processed lines against audit `{expected.audit_run_id}`.", "",
        "## Identity and schema", "",
        f"Processed SHA-256: `{expected.processed_sha256}`. Schema version: `{EXPECTED_VERSIONS[-1]}`. Duplicate policy: `{expected.duplicate_policy}`.", "",
        "## Row and dimension reconciliation", "",
        f"Processed lines: {expected.rows:,}; database lines: {actual.table_counts['transaction_items']:,}. Customers: {actual.table_counts['customers']:,}; products: {actual.table_counts['products']:,}; invoices: {actual.table_counts['invoices']:,}. Full-field mismatches: {actual.fidelity_mismatch_rows}.", "",
        "## Financial reconciliation", "", CURRENCY_NOTE, "",
        financial_paragraph(reconciliation), "",
        "## Quality flags and classifications", "",
    ]
    report += [f"- `{name}`: {count:,}" for name, count in sorted(actual.flag_counts.items())]
    report += ["", "### Candidate classifications", ""]
    report += [f"- `{name}`: {count:,}" for name, count in sorted(actual.classification_counts.items())]
    report += ["", "## Timing and storage", ""]
    if "initial_load" in summary:
        report += [
            (f"Initial committed load: {summary['initial_load']['performance_seconds']['total']:.3f} seconds; "
             f"{summary['initial_load']['records_per_second']} records per second."),
            "",
        ]
    report += [f"- {name}: {value:.3f} seconds" for name, value in durations.items()]
    report += [f"- {name}: {value:,} bytes" for name, value in storage.items()]
    report += ["", "## Idempotency and limitations", "",
               "An identical successful dataset is verified and skipped on repeat execution. A different processed checksum or policy is rejected without replacing existing rows.",
               "", *[f"- {item}" for item in summary["remaining_limitations"]], ""]
    return {
        "database_reconciliation.json": json.dumps(reconciliation, indent=2, ensure_ascii=False) + "\n",
        "database_load_summary.json": json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        "database_load_report.md": "\n".join(report),
    }


def _publish_reports(directory: Path, contents: dict[str, str]) -> tuple[Path, ...]:
    """Stage complete reports and restore old versions if publication fails."""

    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".database-report-", dir=directory) as temporary:
        staging = Path(temporary)
        backup: dict[str, Path] = {}
        published: list[str] = []
        for name, body in contents.items():
            (staging / name).write_text(body, encoding="utf-8")
        try:
            for name in contents:
                target = directory / name
                if target.exists():
                    old = staging / f"{name}.backup"
                    old.write_bytes(target.read_bytes())
                    backup[name] = old
                os.replace(staging / name, target)
                published.append(name)
        except OSError:
            for name in reversed(published):
                target = directory / name
                if name in backup:
                    os.replace(backup[name], target)
                else:
                    target.unlink(missing_ok=True)
            raise
    return tuple(directory / name for name in contents)


def load_database(settings: Settings, database: DatabaseSettings) -> LoadResult:
    """Validate, lock, stage, load, reconcile, and commit one approved dataset."""

    started = time.perf_counter()
    durations: dict[str, float] = {}
    check_connection(database, "writer")
    _verify_migrations(database, settings.project_root)
    phase = time.perf_counter()
    expected = validate_for_loading(settings)
    durations["input_validation"] = time.perf_counter() - phase
    run_id = uuid4().hex
    started_at = datetime.now(UTC)
    outcome = "loaded"
    actual: Reconciliation | None = None
    attempted = False
    try:
        with transaction(database, "writer") as connection:
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL statement_timeout = '30min'")
                cursor.execute("SELECT pg_try_advisory_xact_lock(%s)", (LOCK_KEY,))
                if not cursor.fetchone()[0]:
                    raise ConcurrentLoadError("Another database load is in progress")
            existing = _completed_load(connection, expected)
            attempted = existing is None
            if attempted:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO datarefine.pipeline_runs "
                        "(run_id, source_checksum, processed_checksum, audit_run_id, "
                        "duplicate_policy, started_at, status, input_row_count, "
                        "rejected_row_count, removed_row_count) "
                        "VALUES (%s, %s, %s, %s, %s, %s, 'running', %s, %s, %s)",
                        (run_id, expected.source_sha256, expected.processed_sha256,
                         expected.audit_run_id, expected.duplicate_policy, started_at,
                         expected.raw_rows, expected.rejected_rows,
                         expected.removed_rows),
                    )
            else:
                run_id = existing
                outcome = "already_loaded"
            phase = time.perf_counter()
            staged = copy_to_temporary_stage(connection, expected.path)
            if staged != expected.rows or sha256_file(expected.path) != expected.processed_sha256:
                raise LoadValidationError("Staged data differs from the approved processed file")
            validate_stage(connection, expected)
            durations["staging_load"] = time.perf_counter() - phase
            if attempted:
                phase = time.perf_counter()
                if load_customers(connection) != expected.customer_count:
                    raise LoadValidationError("Customer insertion count differs from input")
                durations["customer_load"] = time.perf_counter() - phase
                phase = time.perf_counter()
                if load_products(connection) != expected.product_count:
                    raise LoadValidationError("Product insertion count differs from input")
                durations["product_load"] = time.perf_counter() - phase
                phase = time.perf_counter()
                if load_invoices(connection) != expected.invoice_count:
                    raise LoadValidationError("Invoice insertion count differs from input")
                durations["invoice_load"] = time.perf_counter() - phase
                validate_dimension_relationships(connection)
                phase = time.perf_counter()
                if load_transaction_items(connection, run_id) != expected.rows:
                    raise LoadValidationError("Transaction insertion count differs from input")
                durations["transaction_item_load"] = time.perf_counter() - phase
            else:
                durations.update(customer_load=0.0, product_load=0.0, invoice_load=0.0, transaction_item_load=0.0)
            phase = time.perf_counter()
            actual = reconcile_loaded_data(connection, expected, run_id)
            durations["reconciliation"] = time.perf_counter() - phase
            if attempted:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE datarefine.pipeline_runs SET loaded_row_count = %s, "
                        "signed_line_amount = %s, completed_at = now(), "
                        "status = 'completed' WHERE run_id = %s",
                        (actual.table_counts["transaction_items"], actual.signed_total, run_id),
                    )
    except ConcurrentLoadError:
        raise
    except Exception as exc:
        if attempted:
            try:
                _record_failed_run(database, expected, run_id, started_at, type(exc).__name__)
            except Exception as record_error:  # noqa: BLE001 - sanitized failure boundary
                LOGGER.error("Failure tracking failed: type=%s", type(record_error).__name__)
        if isinstance(exc, (LoadValidationError, DatabaseError)):
            raise
        raise DatabaseError("Transactional database loading failed") from None
    if actual is None:
        raise DatabaseError("Database reconciliation was not completed")
    with transaction(database, "writer") as connection:
        storage = database_storage(connection)
    durations["total"] = time.perf_counter() - started
    previous = None
    previous_path = settings.reports_dir / "quality" / "database_load_summary.json"
    if outcome == "already_loaded" and previous_path.is_file():
        try:
            previous = json.loads(previous_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            previous = None
    reports = _publish_reports(
        settings.reports_dir / "quality",
        _report_documents(outcome, run_id, expected, actual, durations, storage, previous),
    )
    return LoadResult(outcome, run_id, expected, actual, durations, storage, reports)
