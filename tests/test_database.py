"""Configuration and isolated PostgreSQL integration tests."""

import dataclasses
import shutil
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import psycopg2
import pytest
from psycopg2 import sql

from datarefine.config import DatabaseSettings, load_database_settings
from datarefine.database.configuration import ensure_local_database_environment
from datarefine.database.connection import DatabaseError, check_connection, connect
from datarefine.database.docker import DockerError, wait_for_health
from datarefine.database.migrations import apply_migrations
from datarefine.database.verify import verify_database


def test_database_config_rejects_missing_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("datarefine.config.load_dotenv", lambda *args, **kwargs: None)
    values = {
        "POSTGRES_DB": "datarefine", "POSTGRES_USER": "bootstrap",
        "POSTGRES_HOST": "127.0.0.1", "POSTGRES_PORT": "5432",
        "DB_MIGRATION_USER": "migration", "DB_WRITER_USER": "writer",
        "DB_ANALYST_USER": "analyst",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    for key in ("POSTGRES_PASSWORD", "DB_MIGRATION_PASSWORD", "DB_WRITER_PASSWORD", "DB_ANALYST_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ValueError, match="passwords"):
        load_database_settings()


def test_local_credential_initialization_preserves_existing_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_HOST", "POSTGRES_PORT", "DB_MIGRATION_USER", "DB_WRITER_USER", "DB_ANALYST_USER", "POSTGRES_PASSWORD", "DB_MIGRATION_PASSWORD", "DB_WRITER_PASSWORD", "DB_ANALYST_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    path = tmp_path / ".env"
    path.write_text("CUSTOMER_HMAC_KEY=existing-secret\nPOSTGRES_PASSWORD=existing-db-secret\n", encoding="utf-8")
    added = ensure_local_database_environment(tmp_path)
    text = path.read_text(encoding="utf-8")
    assert "CUSTOMER_HMAC_KEY=existing-secret" in text
    assert "POSTGRES_PASSWORD=existing-db-secret" in text
    assert text.count("POSTGRES_PASSWORD=") == 1
    assert "DB_WRITER_PASSWORD" in added
    assert ensure_local_database_environment(tmp_path) == ()


def test_connection_failure_is_sanitized() -> None:
    original = load_database_settings()
    unreachable = dataclasses.replace(original, port=1)
    with pytest.raises(DatabaseError, match="Database connection failed") as error:
        connect(unreachable, "analyst")
    assert original.analyst_password not in str(error.value)


def test_docker_health_check(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("datarefine.database.docker._run", lambda *args, **kwargs: "healthy")
    wait_for_health(tmp_path / "docker", tmp_path, timeout_seconds=1)
    monkeypatch.setattr("datarefine.database.docker._run", lambda *args, **kwargs: "unhealthy")
    with pytest.raises(DockerError, match="unhealthy"):
        wait_for_health(tmp_path / "docker", tmp_path, timeout_seconds=1)


@pytest.fixture(scope="module")
def isolated_database() -> DatabaseSettings:
    """Create and remove only a uniquely named database owned by this test."""

    settings = load_database_settings()
    name = f"datarefine_test_{uuid4().hex[:12]}"
    bootstrap = connect(settings, "bootstrap")
    bootstrap.autocommit = True
    created = False
    try:
        with bootstrap.cursor() as cursor:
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
        test_settings = dataclasses.replace(settings, database=name)
        applied, skipped = apply_migrations(test_settings, Path(__file__).resolve().parents[1])
        assert len(applied) == 5 and skipped == []
        with bootstrap.cursor() as cursor:
            cursor.execute(
                sql.SQL("REVOKE CREATE ON DATABASE {} FROM {}").format(
                    sql.Identifier(name), sql.Identifier(settings.migration_user),
                )
            )
        yield test_settings
    finally:
        if created and name.startswith("datarefine_test_") and len(name) == len("datarefine_test_") + 12:
            with bootstrap.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = %s AND pid <> pg_backend_pid()", (name,),
                )
                cursor.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
        bootstrap.close()


def test_isolated_migrations_repeatability_and_modification_detection(
    isolated_database: DatabaseSettings, tmp_path: Path,
) -> None:
    root = Path(__file__).resolve().parents[1]
    status = verify_database(isolated_database)
    assert status["application_rows"] == 0
    check_connection(isolated_database, "analyst")
    applied, skipped = apply_migrations(isolated_database, root)
    assert applied == [] and len(skipped) == 5
    modified = tmp_path / "sql" / "migrations"
    modified.mkdir(parents=True)
    for source in (root / "sql" / "migrations").glob("*.sql"):
        shutil.copy2(source, modified / source.name)
    with (modified / "002_create_tables.sql").open("a", encoding="utf-8") as handle:
        handle.write("\n-- changed after application\n")
    with pytest.raises(DatabaseError, match="modified"):
        apply_migrations(isolated_database, tmp_path)


def test_isolated_constraints_and_role_permissions(isolated_database: DatabaseSettings) -> None:
    settings = isolated_database
    connection = connect(settings, "migration")
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO datarefine.pipeline_runs "
                "(run_id, source_checksum, duplicate_policy, status) "
                "VALUES (%s, %s, 'flag', 'running')",
                ("a" * 32, "b" * 64),
            )
            cursor.execute(
                "INSERT INTO datarefine.products "
                "(stock_code, is_administrative_candidate) VALUES (%s, false)",
                ("00001A",),
            )
            cursor.execute(
                "INSERT INTO datarefine.invoices "
                "(invoice_number, customer_key, country, has_cancellation_prefix) "
                "VALUES (%s, NULL, 'UK', false)", ("001",),
            )
            base = (
                "INSERT INTO datarefine.transaction_items "
                "(transaction_line_id, source_row_number, invoice_number, "
                "stock_code, invoice_date, quantity, unit_price, line_amount, "
                "transaction_type, missing_customer, missing_description, "
                "description_imputed, is_placeholder_description, "
                "is_exact_duplicate, has_cancellation_prefix, "
                "has_negative_quantity, has_zero_quantity, has_zero_price, "
                "has_negative_price, is_quantity_outlier, is_price_outlier, "
                "is_administrative_candidate, pipeline_run_id) VALUES "
                "(%s, %s, '001', '00001A', '2009-12-01 08:00:00', "
                "%s, %s, %s, %s, true, true, false, false, false, "
                "false, %s, false, %s, %s, false, false, false, %s)"
            )
            def insert_line(line_id: str, position: int, quantity: int, price: str, amount: str, kind: str, negative_quantity: bool, zero_price: bool, negative_price: bool) -> None:
                cursor.execute(base, (line_id, position, quantity, price, amount, kind, negative_quantity, zero_price, negative_price, "a" * 32))

            insert_line("c" * 64, 1, -2, "1.234", "-2.468", "non_cancellation_negative_quantity", True, False, False)
            insert_line("d" * 64, 2, 1, "0", "0", "zero_price_event", False, True, False)
            insert_line("e" * 64, 3, 1, "-0.250", "-0.250", "negative_price_adjustment", False, False, True)
            cursor.execute("SELECT customer_key FROM datarefine.invoices WHERE invoice_number = '001'")
            assert cursor.fetchone()[0] is None
            cursor.execute("SELECT unit_price, line_amount FROM datarefine.transaction_items WHERE source_row_number = 1")
            assert cursor.fetchone() == (Decimal("1.234"), Decimal("-2.468"))
            for args in (
                ("c" * 64, 4, 1, "1", "1", "sale_candidate", False, False, False),
                ("f" * 64, 4, 1, "1", "2", "sale_candidate", False, False, False),
                ("f" * 64, 4, 1, "1", "1", "not_a_type", False, False, False),
                ("f" * 64, -1, 1, "1", "1", "sale_candidate", False, False, False),
            ):
                cursor.execute("SAVEPOINT invalid_case")
                with pytest.raises(psycopg2.Error):
                    insert_line(*args)
                cursor.execute("ROLLBACK TO SAVEPOINT invalid_case")
            cursor.execute("SAVEPOINT invalid_fk")
            with pytest.raises(psycopg2.Error):
                cursor.execute(
                    "INSERT INTO datarefine.invoices "
                    "(invoice_number, customer_key, country, has_cancellation_prefix) "
                    "VALUES ('002', %s, 'UK', false)", ("f" * 64,),
                )
            cursor.execute("ROLLBACK TO SAVEPOINT invalid_fk")
        connection.commit()
    finally:
        connection.close()
    writer = connect(settings, "writer")
    try:
        with writer.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM datarefine.transaction_items")
            assert cursor.fetchone()[0] == 3
            cursor.execute(
                "INSERT INTO datarefine.products "
                "(stock_code, is_administrative_candidate) VALUES ('writer_test', true)"
            )
            cursor.execute(
                "UPDATE datarefine.products SET reference_description = 'test' "
                "WHERE stock_code = 'writer_test'"
            )
            cursor.execute("SAVEPOINT no_schema")
            with pytest.raises(psycopg2.Error):
                cursor.execute("CREATE TABLE datarefine.forbidden (id int)")
            cursor.execute("ROLLBACK TO SAVEPOINT no_schema")
        writer.commit()
    finally:
        writer.close()
    analyst = connect(settings, "analyst")
    try:
        with analyst.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM datarefine.transaction_items")
            assert cursor.fetchone()[0] == 3
            cursor.execute("SAVEPOINT no_write")
            with pytest.raises(psycopg2.Error):
                cursor.execute("DELETE FROM datarefine.transaction_items")
            cursor.execute("ROLLBACK TO SAVEPOINT no_write")
    finally:
        analyst.close()


def test_restricted_roles_reject_unauthorized_operations(isolated_database: DatabaseSettings) -> None:
    """Exercise forbidden DDL, DML, role changes, and staging privileges."""

    def reject(cursor, statement: str) -> None:
        cursor.execute("SAVEPOINT denied_operation")
        with pytest.raises(psycopg2.Error):
            cursor.execute(statement)
        cursor.execute("ROLLBACK TO SAVEPOINT denied_operation")

    writer = connect(isolated_database, "writer")
    try:
        with writer.cursor() as cursor:
            cursor.execute("CREATE TEMP TABLE phase8_stage_probe (value text) ON COMMIT DROP")
            for statement in (
                "DELETE FROM datarefine.products",
                "TRUNCATE datarefine.products",
                "ALTER TABLE datarefine.products ADD COLUMN forbidden text",
                "CREATE ROLE phase8_forbidden_role",
                "CREATE TABLE public.phase8_forbidden_table (id integer)",
            ):
                reject(cursor, statement)
        writer.rollback()
    finally:
        writer.close()
    analyst = connect(isolated_database, "analyst")
    try:
        with analyst.cursor() as cursor:
            for statement in (
                "INSERT INTO datarefine.products(stock_code,is_administrative_candidate) VALUES ('x',false)",
                "UPDATE datarefine.products SET reference_description='x'",
                "DELETE FROM datarefine.products",
                "TRUNCATE datarefine.products",
                "ALTER TABLE datarefine.products ADD COLUMN forbidden text",
                "CREATE ROLE phase8_forbidden_role",
                "CREATE TEMP TABLE phase8_forbidden_stage (value text)",
            ):
                reject(cursor, statement)
        analyst.rollback()
    finally:
        analyst.close()
