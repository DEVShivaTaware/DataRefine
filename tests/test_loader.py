"""Isolated end-to-end loader, rollback, concurrency, and rejection tests."""

import csv
import dataclasses
import json
import shutil
from pathlib import Path
from uuid import uuid4

import pytest
from psycopg2 import sql
from test_audit import _fixture as audit_fixture

from datarefine.acquisition import sha256_file
from datarefine.audit import audit_dataset
from datarefine.config import DatabaseSettings, Settings, load_database_settings
from datarefine.database.connection import connect
from datarefine.database.load_validation import (
    LoadValidationError,
    validate_for_loading,
)
from datarefine.database.loader import (
    LOCK_KEY,
    ConcurrentLoadError,
    load_database,
)
from datarefine.database.migrations import apply_migrations
from datarefine.database.staging import validate_dimension_relationships


@pytest.fixture
def isolated_loader_database() -> DatabaseSettings:
    """Create only one uniquely named test database and drop it after use."""

    settings = load_database_settings()
    name = f"datarefine_test_{uuid4().hex[:12]}"
    admin = connect(settings, "bootstrap")
    admin.autocommit = True
    created = False
    try:
        with admin.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            created = True
            cursor.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name)))
            for role in (settings.migration_user, settings.writer_user, settings.analyst_user):
                cursor.execute(
                    sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                        sql.Identifier(name), sql.Identifier(role),
                    )
                )
            cursor.execute(
                sql.SQL("GRANT CREATE ON DATABASE {} TO {}").format(
                    sql.Identifier(name), sql.Identifier(settings.migration_user),
                )
            )
        isolated = dataclasses.replace(settings, database=name)
        applied, _ = apply_migrations(isolated, Path(__file__).resolve().parents[1])
        assert len(applied) == 5
        with admin.cursor() as cursor:
            cursor.execute(
                sql.SQL("REVOKE CREATE ON DATABASE {} FROM {}").format(
                    sql.Identifier(name), sql.Identifier(settings.migration_user),
                )
            )
        yield isolated
    finally:
        if created and name.startswith("datarefine_test_") and len(name) == len("datarefine_test_") + 12:
            with admin.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = %s AND pid <> pg_backend_pid()", (name,),
                )
                cursor.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
        admin.close()


def _approved_fixture(tmp_path: Path) -> Settings:
    settings = audit_fixture(tmp_path)
    quality = settings.reports_dir / "quality"
    run_id = uuid4().hex
    for name in ("cleaning_operations.json", "duplicate_policy_comparison.json"):
        path = quality / name
        document = json.loads(path.read_text(encoding="utf-8"))
        document["cleaning_run_id"] = run_id
        path.write_text(json.dumps(document), encoding="utf-8")
    audit_dataset(settings)
    target = tmp_path / "sql" / "migrations"
    shutil.copytree(Path(__file__).resolve().parents[1] / "sql" / "migrations", target)
    return settings


def _mutate_processed(settings: Settings, mutate) -> None:
    path = settings.processed_dir / "cleaned_retail.csv"
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames
        rows = list(reader)
    mutate(rows)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def test_small_approved_load_and_repeatability(
    tmp_path: Path, isolated_loader_database: DatabaseSettings,
) -> None:
    settings = _approved_fixture(tmp_path)
    first = load_database(settings, isolated_loader_database)
    assert first.outcome == "loaded"
    assert first.reconciliation.table_counts["transaction_items"] == 3
    assert first.reconciliation.table_counts["customers"] == 1
    assert first.reconciliation.table_counts["products"] == 1
    assert first.reconciliation.table_counts["invoices"] == 2
    assert first.reconciliation.fidelity_mismatch_rows == 0
    second = load_database(settings, isolated_loader_database)
    assert second.outcome == "already_loaded"
    assert second.run_id == first.run_id
    assert second.reconciliation.table_counts == first.reconciliation.table_counts
    report = json.loads((settings.reports_dir / "quality" / "database_load_summary.json").read_text(encoding="utf-8"))
    assert report["outcome"] == "already_loaded"
    assert report["financial_reconciliation"]["difference"] in {"0", "0.000"}
    assert report["initial_load"]["performance_seconds"]["total"] > 0


def test_stale_and_invalid_processed_data_are_rejected(tmp_path: Path) -> None:
    settings = _approved_fixture(tmp_path)
    _mutate_processed(settings, lambda rows: rows.__delitem__(-1))
    with pytest.raises(LoadValidationError, match="stale"):
        validate_for_loading(settings)
    settings = _approved_fixture(tmp_path / "precision")

    def invalid_price(rows):
        rows[0]["unit_price"] = "1.2345"
        rows[0]["line_amount"] = "2.4690"

    _mutate_processed(settings, invalid_price)
    _accept_mutated_checksum(settings)
    with pytest.raises(LoadValidationError, match="scale"):
        validate_for_loading(settings)


def test_missing_schema_and_failed_audit_are_rejected(tmp_path: Path) -> None:
    settings = _approved_fixture(tmp_path)
    (settings.processed_dir / "cleaned_retail.csv").unlink()
    with pytest.raises(LoadValidationError, match="missing"):
        validate_for_loading(settings)
    settings = _approved_fixture(tmp_path / "schema")
    path = settings.processed_dir / "cleaned_retail.csv"
    body = path.read_text(encoding="utf-8")
    path.write_text(body.replace("transaction_line_id", "wrong_line_id", 1), encoding="utf-8")
    _accept_mutated_checksum(settings)
    with pytest.raises(LoadValidationError, match="schema"):
        validate_for_loading(settings)
    settings = _approved_fixture(tmp_path / "audit")
    path = settings.reports_dir / "quality" / "cleaning_summary.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["overall_audit_status"] = "failed"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(LoadValidationError, match="unaudited"):
        validate_for_loading(settings)


def _accept_mutated_checksum(settings: Settings) -> None:
    """Keep a synthetic fixture's identity metadata current to test field rules."""

    quality = settings.reports_dir / "quality"
    new_hash = sha256_file(settings.processed_dir / "cleaned_retail.csv")
    for name in ("cleaning_operations.json", "cleaning_summary.json", "cleaned_profile.json"):
        path = quality / name
        content = json.loads(path.read_text(encoding="utf-8"))
        content["processed_sha256"] = new_hash
        path.write_text(json.dumps(content), encoding="utf-8")


def test_duplicate_lineage_and_invoice_conflict(tmp_path: Path) -> None:
    settings = _approved_fixture(tmp_path)

    def duplicate_id(rows):
        rows[1]["transaction_line_id"] = rows[0]["transaction_line_id"]

    _mutate_processed(settings, duplicate_id)
    _accept_mutated_checksum(settings)
    with pytest.raises(LoadValidationError, match="lineage"):
        validate_for_loading(settings)
    settings = _approved_fixture(tmp_path / "invoice")

    def conflict(rows):
        rows[1]["customer_key"] = ""
        rows[1]["missing_customer"] = "true"

    _mutate_processed(settings, conflict)
    _accept_mutated_checksum(settings)
    with pytest.raises(LoadValidationError, match="Invoice-level"):
        validate_for_loading(settings)


def test_product_conflict_preserves_historical_descriptions(
    tmp_path: Path, isolated_loader_database: DatabaseSettings,
) -> None:
    settings = _approved_fixture(tmp_path)

    def conflicting_description(rows):
        rows[2]["description"] = "Different Historical Name"
        rows[2]["description_imputed"] = "false"

    _mutate_processed(settings, conflicting_description)
    _accept_mutated_checksum(settings)
    result = load_database(settings, isolated_loader_database)
    assert result.outcome == "loaded"
    connection = connect(isolated_loader_database, "analyst")
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT reference_description FROM datarefine.products WHERE stock_code = '00001'")
            assert cursor.fetchone()[0] is None
            cursor.execute("SELECT COUNT(DISTINCT description) FROM datarefine.transaction_items")
            assert cursor.fetchone()[0] == 2
    finally:
        connection.close()


def test_missing_stage_relationship_is_rejected(
    isolated_loader_database: DatabaseSettings,
) -> None:
    connection = connect(isolated_loader_database, "writer")
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "CREATE TEMP TABLE stage_retail "
                "(invoice_number TEXT, stock_code TEXT, customer_key TEXT)"
            )
            cursor.execute(
                "INSERT INTO stage_retail VALUES ('absent', 'unknown', NULL)"
            )
        with pytest.raises(LoadValidationError, match="relationships"):
            validate_dimension_relationships(connection)
    finally:
        connection.rollback()
        connection.close()


def test_transaction_rollback_and_failed_run_tracking(
    tmp_path: Path, isolated_loader_database: DatabaseSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _approved_fixture(tmp_path)

    def fail_items(*args):
        raise LoadValidationError("synthetic item failure")

    monkeypatch.setattr("datarefine.database.loader.load_transaction_items", fail_items)
    with pytest.raises(LoadValidationError, match="synthetic"):
        load_database(settings, isolated_loader_database)
    connection = connect(isolated_loader_database, "writer")
    try:
        with connection.cursor() as cursor:
            for table in ("customers", "products", "invoices", "transaction_items"):
                cursor.execute(sql.SQL("SELECT COUNT(*) FROM datarefine.{}").format(sql.Identifier(table)))
                assert cursor.fetchone()[0] == 0
            cursor.execute("SELECT status, error_summary FROM datarefine.pipeline_runs")
            assert cursor.fetchall() == [("failed", "LoadValidationError")]
    finally:
        connection.close()


def test_concurrent_load_is_rejected(
    tmp_path: Path, isolated_loader_database: DatabaseSettings,
) -> None:
    settings = _approved_fixture(tmp_path)
    holder = connect(isolated_loader_database, "writer")
    try:
        with holder.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        with pytest.raises(ConcurrentLoadError):
            load_database(settings, isolated_loader_database)
    finally:
        holder.rollback()
        holder.close()
