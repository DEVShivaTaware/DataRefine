"""Independent relational row, quality, financial, and fidelity reconciliation."""

from dataclasses import dataclass
from decimal import Decimal

from psycopg2 import sql
from psycopg2.extensions import connection as PGConnection

from datarefine.database.load_validation import (
    FLAGS,
    LoadValidationError,
    ValidatedInput,
)


@dataclass(frozen=True)
class Reconciliation:
    """Actual database aggregates checked against the approved processed CSV."""

    table_counts: dict[str, int]
    flag_counts: dict[str, int]
    classification_counts: dict[str, int]
    signed_total: Decimal
    positive_total: Decimal
    negative_total: Decimal
    zero_amount_rows: int
    by_classification: dict[str, Decimal]
    by_country: dict[str, Decimal]
    by_year: dict[int, Decimal]
    fidelity_mismatch_rows: int


def _group_amounts(connection: PGConnection, query: str) -> dict:
    with connection.cursor() as cursor:
        cursor.execute(query)
        return {row[0]: row[1] for row in cursor.fetchall()}


def reconcile_loaded_data(
    connection: PGConnection, expected: ValidatedInput, run_id: str,
) -> Reconciliation:
    """Verify all five tables and full staged-to-relational line semantics."""

    counts = {}
    with connection.cursor() as cursor:
        for table in ("customers", "products", "invoices", "pipeline_runs", "transaction_items"):
            cursor.execute(
                sql.SQL("SELECT COUNT(*) FROM datarefine.{}").format(sql.Identifier(table))
            )
            counts[table] = cursor.fetchone()[0]
        if (
            counts["customers"] != expected.customer_count
            or counts["products"] != expected.product_count
            or counts["invoices"] != expected.invoice_count
            or counts["transaction_items"] != expected.rows
        ):
            raise LoadValidationError("Database dimension or line counts do not reconcile")
        cursor.execute(
            "SELECT COUNT(*), COUNT(DISTINCT transaction_line_id), "
            "COUNT(DISTINCT source_row_number), MIN(source_row_number), "
            "MAX(source_row_number) FROM datarefine.transaction_items "
            "WHERE pipeline_run_id = %s", (run_id,),
        )
        count, ids, positions, minimum, maximum = cursor.fetchone()
        if count != expected.rows or ids != count or positions != count or minimum < 1 or maximum > expected.raw_rows:
            raise LoadValidationError("Database line identifiers or source positions do not reconcile")
        cursor.execute(
            "SELECT COUNT(*) FILTER (WHERE i.invoice_number IS NULL), "
            "COUNT(*) FILTER (WHERE p.stock_code IS NULL), "
            "COUNT(*) FILTER (WHERE v.customer_key IS NOT NULL AND c.customer_key IS NULL) "
            "FROM datarefine.transaction_items t "
            "LEFT JOIN datarefine.invoices i ON i.invoice_number = t.invoice_number "
            "LEFT JOIN datarefine.products p ON p.stock_code = t.stock_code "
            "LEFT JOIN datarefine.invoices v ON v.invoice_number = t.invoice_number "
            "LEFT JOIN datarefine.customers c ON c.customer_key = v.customer_key "
            "WHERE t.pipeline_run_id = %s", (run_id,),
        )
        if any(cursor.fetchone()):
            raise LoadValidationError("Database foreign-key relationships do not reconcile")
        flag_fields = sql.SQL(", ").join(
            sql.SQL("COUNT(*) FILTER (WHERE {})").format(sql.Identifier(name))
            for name in FLAGS
        )
        cursor.execute(
            sql.SQL("SELECT {} FROM datarefine.transaction_items WHERE pipeline_run_id = %s").format(flag_fields),
            (run_id,),
        )
        flag_counts = dict(zip(FLAGS, cursor.fetchone(), strict=True))
        if flag_counts != {name: expected.flag_counts.get(name, 0) for name in FLAGS}:
            raise LoadValidationError("Database quality flags do not reconcile")
        cursor.execute(
            "SELECT transaction_type, COUNT(*) FROM datarefine.transaction_items "
            "WHERE pipeline_run_id = %s GROUP BY transaction_type", (run_id,),
        )
        classes = dict(cursor.fetchall())
        if classes != expected.classification_counts or sum(classes.values()) != expected.rows:
            raise LoadValidationError("Database classification counts do not reconcile")
        cursor.execute(
            "SELECT COALESCE(SUM(line_amount), 0), "
            "COALESCE(SUM(line_amount) FILTER (WHERE line_amount > 0), 0), "
            "COALESCE(SUM(line_amount) FILTER (WHERE line_amount < 0), 0), "
            "COUNT(*) FILTER (WHERE line_amount = 0) "
            "FROM datarefine.transaction_items WHERE pipeline_run_id = %s",
            (run_id,),
        )
        signed, positive, negative, zero_count = cursor.fetchone()
        if (signed, positive, negative, zero_count) != (
            expected.signed_total, expected.positive_total,
            expected.negative_total, expected.zero_amount_rows,
        ):
            raise LoadValidationError("Database financial totals do not reconcile")
        cursor.execute(
            "SELECT transaction_type, SUM(line_amount) "
            "FROM datarefine.transaction_items WHERE pipeline_run_id = %s "
            "GROUP BY transaction_type", (run_id,),
        )
        by_class = dict(cursor.fetchall())
        cursor.execute(
            "SELECT i.country, SUM(t.line_amount) "
            "FROM datarefine.transaction_items t "
            "JOIN datarefine.invoices i ON i.invoice_number = t.invoice_number "
            "WHERE t.pipeline_run_id = %s GROUP BY i.country", (run_id,),
        )
        by_country = dict(cursor.fetchall())
        cursor.execute(
            "SELECT EXTRACT(YEAR FROM invoice_date)::INTEGER, SUM(line_amount) "
            "FROM datarefine.transaction_items WHERE pipeline_run_id = %s "
            "GROUP BY EXTRACT(YEAR FROM invoice_date)", (run_id,),
        )
        by_year = dict(cursor.fetchall())
        if by_class != expected.by_classification or by_country != expected.by_country or by_year != expected.by_year:
            raise LoadValidationError("Grouped database financial totals do not reconcile")
        cursor.execute(
            "SELECT COUNT(*) FROM stage_retail s FULL JOIN "
            "datarefine.transaction_items t ON t.transaction_line_id = s.transaction_line_id "
            "LEFT JOIN datarefine.invoices i ON i.invoice_number = t.invoice_number "
            "LEFT JOIN datarefine.products p ON p.stock_code = t.stock_code "
            "WHERE s.transaction_line_id IS NULL OR t.transaction_line_id IS NULL "
            "OR s.source_row_number::BIGINT IS DISTINCT FROM t.source_row_number "
            "OR s.invoice_number IS DISTINCT FROM t.invoice_number "
            "OR s.stock_code IS DISTINCT FROM t.stock_code "
            "OR s.invoice_date::TIMESTAMP IS DISTINCT FROM t.invoice_date "
            "OR s.description IS DISTINCT FROM t.description "
            "OR s.quantity::INTEGER IS DISTINCT FROM t.quantity "
            "OR s.unit_price::NUMERIC IS DISTINCT FROM t.unit_price "
            "OR s.line_amount::NUMERIC IS DISTINCT FROM t.line_amount "
            "OR s.transaction_type IS DISTINCT FROM t.transaction_type "
            "OR s.customer_key IS DISTINCT FROM i.customer_key "
            "OR s.country IS DISTINCT FROM i.country "
            "OR s.is_administrative_candidate::BOOLEAN IS DISTINCT FROM p.is_administrative_candidate "
            + " ".join(
                f"OR s.{name}::BOOLEAN IS DISTINCT FROM t.{name}"
                for name in FLAGS
            )
        )
        mismatch = cursor.fetchone()[0]
        if mismatch:
            raise LoadValidationError("Relational records do not preserve staged line semantics")
    return Reconciliation(
        counts, flag_counts, classes, signed, positive, negative, zero_count,
        by_class, by_country, by_year, mismatch,
    )


def database_storage(connection: PGConnection) -> dict[str, int]:
    """Measure actual application table, index, and database storage in bytes."""

    table_bytes = index_bytes = 0
    with connection.cursor() as cursor:
        for table in ("customers", "products", "invoices", "pipeline_runs", "transaction_items"):
            cursor.execute(
                "SELECT pg_relation_size(%s::regclass), pg_indexes_size(%s::regclass)",
                (f"datarefine.{table}", f"datarefine.{table}"),
            )
            body, indexes = cursor.fetchone()
            table_bytes += body
            index_bytes += indexes
        cursor.execute("SELECT pg_database_size(current_database())")
        total = cursor.fetchone()[0]
    return {
        "application_table_bytes": table_bytes,
        "application_index_bytes": index_bytes,
        "database_total_bytes": total,
    }
