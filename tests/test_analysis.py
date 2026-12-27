"""Synthetic SQL analytics tests in a disposable PostgreSQL database."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from psycopg2.errors import InsufficientPrivilege

from datarefine.acquisition import sha256_file
from datarefine.analysis import query_runner, reporting
from datarefine.analysis.metrics import BRIDGE_SQL, OVERALL_ORDERS_SQL, bridge_totals
from datarefine.analysis.query_runner import QUERIES, AnalysisError, approved_query
from datarefine.analysis.reporting import _cell
from datarefine.config import DatabaseSettings, Settings
from datarefine.database.connection import connect

ROOT = Path(__file__).resolve().parents[1]
pytest_plugins = ("test_loader",)


def _seed(settings: DatabaseSettings) -> None:
    """Create a six-line, two-product fixture with a missing reporting month."""

    connection = connect(settings, "writer")
    try:
        with connection.cursor() as cursor:
            for key in ("a" * 64, "b" * 64):
                cursor.execute("INSERT INTO datarefine.customers(customer_key) VALUES (%s)", (key,))
            for code in ("P1", "P2"):
                cursor.execute(
                    "INSERT INTO datarefine.products(stock_code,is_administrative_candidate) VALUES (%s,FALSE)",
                    (code,),
                )
            invoices = (
                ("S1", "a" * 64, "UK", False), ("S2", None, "FR", False),
                ("C1", "a" * 64, "UK", True), ("S3", "b" * 64, "UK", False),
                ("S4", "a" * 64, "UK", False),
            )
            for row in invoices:
                cursor.execute(
                    "INSERT INTO datarefine.invoices(invoice_number,customer_key,country,has_cancellation_prefix) VALUES (%s,%s,%s,%s)",
                    row,
                )
            cursor.execute(
                "INSERT INTO datarefine.pipeline_runs(run_id,source_checksum,processed_checksum,audit_run_id,duplicate_policy,status,completed_at,input_row_count,loaded_row_count,rejected_row_count,removed_row_count,signed_line_amount) "
                "VALUES (%s,%s,%s,%s,'flag','completed',now(),6,6,0,0,35)",
                ("f" * 32, "e" * 64, "d" * 64, "c" * 32),
            )
            lines = (
                ("S1", "P1", "2020-01-10", 2, 10, "sale_candidate", False),
                ("S2", "P2", "2020-01-11", 1, 5, "sale_candidate", False),
                ("S3", "P1", "2020-03-10", 1, 10, "sale_candidate", False),
                ("C1", "P1", "2020-03-11", -1, 10, "cancellation_candidate", False),
                ("S4", "P2", "2020-04-10", 1, 5, "sale_candidate", False),
                ("S4", "P2", "2020-04-10", 1, 5, "sale_candidate", True),
            )
            for index, (invoice, product, day, quantity, price, kind, duplicate) in enumerate(lines, 1):
                cursor.execute(
                    "INSERT INTO datarefine.transaction_items(" 
                    "transaction_line_id,source_row_number,invoice_number,stock_code,invoice_date,quantity,unit_price,line_amount,transaction_type,"
                    "missing_customer,missing_description,description_imputed,is_placeholder_description,is_exact_duplicate,has_cancellation_prefix,"
                    "has_negative_quantity,has_zero_quantity,has_zero_price,has_negative_price,is_quantity_outlier,is_price_outlier,is_administrative_candidate,pipeline_run_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,TRUE,FALSE,FALSE,%s,%s,%s,FALSE,FALSE,FALSE,FALSE,FALSE,FALSE,%s)",
                    (f"{index:064x}", index, invoice, product, day, quantity, price, quantity * price,
                     kind, invoice == "S2", duplicate, invoice == "C1", quantity < 0, "f" * 32),
                )
        connection.commit()
    finally:
        connection.close()


def _query(cursor, name: str, **params) -> list[dict]:
    cursor.execute(approved_query(ROOT, name), {"top_n": None, "min_sales_units": 1, **params})
    columns = [item[0] for item in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def test_all_queries_on_isolated_fixture(isolated_loader_database: DatabaseSettings) -> None:
    """Exercise populations, missing months, ranks, ratios, RFM, and sensitivity."""

    _seed(isolated_loader_database)
    connection = connect(isolated_loader_database, "analyst")
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            monthly = _query(cursor, QUERIES[0])
            assert [row["gross_candidate_sales"] for row in monthly] == [20 + 5, 0, 10, 10]
            assert monthly[1]["month_start"].month == 2
            assert monthly[1]["qualifying_purchase_invoices"] == 0
            assert monthly[1]["average_order_value"] is None
            assert monthly[0]["average_order_value"] == Decimal("12.5")
            assert monthly[2]["cancellation_value"] == 10
            assert monthly[0]["is_partial_month"] and monthly[-1]["is_partial_month"]
            country = _query(cursor, QUERIES[1])
            assert sum(row["gross_candidate_sales"] for row in country) == 45
            assert next(row for row in country if row["country"] == "FR")["distinct_purchasing_customers"] == 0
            assert len(_query(cursor, QUERIES[1], top_n=1)) == 1
            product = _query(cursor, QUERIES[2])
            assert [(row["stock_code"], row["gross_candidate_sales"], row["product_sales_rank"]) for row in product] == [("P1", 30, 1), ("P2", 15, 2)]
            customer = _query(cursor, QUERIES[3])
            assert sum(row["customer_count"] for row in customer) == 2
            assert sum(row["gross_candidate_sales"] for row in customer) == 40
            assert all("customer_key" not in row for row in customer)
            growth = _query(cursor, QUERIES[4])
            assert growth[0]["gross_growth_status"] == "no_previous_month"
            assert growth[1]["gross_growth_pct"] is None
            assert growth[2]["gross_growth_status"] == "zero_gross_base"
            assert growth[3]["gross_growth_status"] == "partial_period"
            cancellations = _query(cursor, QUERIES[5])
            assert cancellations[0]["stock_code"] == "P1"
            assert abs(cancellations[0]["cancellation_to_sales_unit_pct"] - Decimal(100) / 3) < Decimal("0.000000000000001")
            assert not _query(cursor, QUERIES[5], min_sales_units=4)
            rfm = _query(cursor, QUERIES[6])
            assert sum(row["customer_count"] for row in rfm) == 2
            assert {row["reference_date"].isoformat() for row in rfm} == {"2020-04-11"}
            assert sum(row["gross_candidate_sales"] for row in rfm) == 40
            assert min(row["min_recency_days"] for row in rfm) == 1
            assert sum(row["total_purchase_invoices"] for row in rfm) == 3
            assert all("customer_key" not in row for row in rfm)
            concentration = _query(cursor, QUERIES[7])
            assert [row["products_to_80_pct"] for row in concentration] == [2, 2]
            assert concentration[-1]["cumulative_sales_amount"] == 45
            cursor.execute(BRIDGE_SQL)
            names = [item[0] for item in cursor.description]
            bridge = bridge_totals([dict(zip(names, row, strict=True)) for row in cursor.fetchall()])
            assert bridge["gross_candidate_sales"] == "45.000"
            assert bridge["cancellation_value"] == "10.000"
            assert bridge["net_candidate_sales"] == "35.000"
            assert bridge["without_flagged_duplicates_gross"] == "40.000"
            assert bridge["flagged_duplicate_lines"] == 1
            cursor.execute(OVERALL_ORDERS_SQL)
            assert cursor.fetchone()[0] == 4
            cursor.execute("SELECT COUNT(*) FROM datarefine.transaction_items")
            assert cursor.fetchone()[0] == 6
        connection.commit()
    finally:
        connection.close()


def test_query_allowlist_and_csv_safety(tmp_path: Path) -> None:
    """Reject outside SQL and neutralize spreadsheet formulas in text."""

    with pytest.raises(AnalysisError, match="not approved"):
        approved_query(ROOT, "../../secrets")
    assert _cell("=1+1") == "'=1+1"
    assert _cell(" @SUM(A1)") == "' @SUM(A1)"
    assert _cell(Decimal("-1.250")) == "-1.250"


def test_product_rank_tie_is_deterministic(isolated_loader_database: DatabaseSettings) -> None:
    """Equal product gross values share rank with stable stock-code order."""

    _seed(isolated_loader_database)
    writer = connect(isolated_loader_database, "writer")
    try:
        with writer.cursor() as cursor:
            cursor.execute(
                "INSERT INTO datarefine.transaction_items("
                "transaction_line_id,source_row_number,invoice_number,stock_code,invoice_date,"
                "quantity,unit_price,line_amount,transaction_type,missing_customer,missing_description,"
                "description_imputed,is_placeholder_description,is_exact_duplicate,has_cancellation_prefix,"
                "has_negative_quantity,has_zero_quantity,has_zero_price,has_negative_price,is_quantity_outlier,"
                "is_price_outlier,is_administrative_candidate,pipeline_run_id) "
                "VALUES (%s,7,'S4','P2','2020-04-10',3,5,15,'sale_candidate',FALSE,TRUE,FALSE,FALSE,FALSE,FALSE,FALSE,FALSE,FALSE,FALSE,FALSE,FALSE,FALSE,%s)",
                (f"{7:064x}", "f" * 32),
            )
        writer.commit()
    finally:
        writer.close()
    analyst = connect(isolated_loader_database, "analyst")
    try:
        with analyst.cursor() as cursor:
            rows = _query(cursor, QUERIES[2])
            assert [(row["stock_code"], row["product_sales_rank"]) for row in rows] == [("P1", 1), ("P2", 1)]
        analyst.commit()
    finally:
        analyst.close()


def test_analyst_role_is_read_only(isolated_loader_database: DatabaseSettings) -> None:
    """Reject application writes from the analyst credential."""

    connection = connect(isolated_loader_database, "analyst")
    try:
        with connection.cursor() as cursor, pytest.raises(InsufficientPrivilege):
            cursor.execute("INSERT INTO datarefine.products(stock_code,is_administrative_candidate) VALUES ('X',FALSE)")
        connection.rollback()
    finally:
        connection.close()


def test_query_runner_and_publication_on_isolated_database(
    isolated_loader_database: DatabaseSettings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise the full read-only runner and staged aggregate publication."""

    _seed(isolated_loader_database)
    processed = tmp_path / "data/processed"
    quality = tmp_path / "reports/quality"
    processed.mkdir(parents=True)
    quality.mkdir(parents=True)
    file = processed / "cleaned_retail.csv"
    file.write_text("isolated fixture\n", encoding="utf-8")
    digest = sha256_file(file)
    writer = connect(isolated_loader_database, "writer")
    try:
        with writer.cursor() as cursor:
            cursor.execute("UPDATE datarefine.pipeline_runs SET processed_checksum=%s WHERE run_id=%s", (digest, "f" * 32))
        writer.commit()
    finally:
        writer.close()
    (quality / "cleaning_summary.json").write_text(json.dumps({"overall_audit_status": "passed", "processed_sha256": digest, "audit_run_id": "c" * 32, "source_sha256": "e" * 64}), encoding="utf-8")
    (quality / "database_load_summary.json").write_text(json.dumps({"outcome": "loaded", "processed_sha256": digest, "loaded_record_count": 6, "run_id": "f" * 32, "quality_flag_counts": {"is_exact_duplicate": 1}, "financial_reconciliation": {"database_signed_line_amount": "35"}}), encoding="utf-8")
    settings = Settings(tmp_path, tmp_path / "data/raw", processed, tmp_path / "data/rejected", tmp_path / "reports", tmp_path / "logs", 1000)
    monkeypatch.setattr(query_runner, "load_settings", lambda: settings)
    monkeypatch.setattr(query_runner, "load_database_settings", lambda: isolated_loader_database)
    monkeypatch.setattr(query_runner, "verify_database", lambda _: {"migrations": ["005_grant_temp_staging.sql"]})
    monkeypatch.setattr(query_runner, "approved_query", lambda _, name: approved_query(ROOT, name))
    execution = query_runner.execute_analysis(1)
    assert execution["database_rows"] == 6
    assert execution["bridge"]["total_signed_transaction_amount"] == "35.000"
    summary = reporting.publish_analysis(tmp_path, execution)
    assert summary["validation_status"] == "passed"
    assert len(summary["analytical_csv_sha256"]) == 8
    assert "customer_key" not in (tmp_path / "reports/analysis/analysis_summary.json").read_text(encoding="utf-8")
