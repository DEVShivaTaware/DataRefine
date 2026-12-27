"""Session-local PostgreSQL COPY staging and relational dimension loading."""

from pathlib import Path

from psycopg2 import sql
from psycopg2.extensions import connection as PGConnection

from datarefine.cleaning.pipeline import PROCESSED_COLUMNS
from datarefine.database.load_validation import LoadValidationError, ValidatedInput


def copy_to_temporary_stage(connection: PGConnection, path: Path) -> int:
    """COPY the approved CSV into a transaction-scoped text staging table."""

    with connection.cursor() as cursor:
        columns = sql.SQL(", ").join(
            sql.SQL("{} TEXT").format(sql.Identifier(name))
            for name in PROCESSED_COLUMNS
        )
        cursor.execute(
            sql.SQL("CREATE TEMP TABLE stage_retail ({}) ON COMMIT DROP").format(columns)
        )
        with path.open("r", encoding="utf-8", newline="") as handle:
            cursor.copy_expert(
                "COPY stage_retail FROM STDIN WITH (FORMAT CSV, HEADER TRUE, NULL '')",
                handle,
            )
        cursor.execute("SELECT COUNT(*) FROM stage_retail")
        return cursor.fetchone()[0]


def validate_stage(connection: PGConnection, expected: ValidatedInput) -> None:
    """Reject duplicate keys, changed fields, rounding, and invoice conflicts."""

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*), COUNT(DISTINCT transaction_line_id), "
            "COUNT(DISTINCT source_row_number::BIGINT), "
            "COUNT(DISTINCT customer_key), COUNT(DISTINCT stock_code), "
            "COUNT(DISTINCT invoice_number) FROM stage_retail"
        )
        count, line_ids, positions, customers, products, invoices = cursor.fetchone()
        if (count, line_ids, positions, customers, products, invoices) != (
            expected.rows, expected.rows, expected.rows,
            expected.customer_count, expected.product_count, expected.invoice_count,
        ):
            raise LoadValidationError("Staging counts or identifiers do not reconcile")
        cursor.execute(
            "SELECT COUNT(*) FROM stage_retail WHERE "
            "unit_price::NUMERIC <> round(unit_price::NUMERIC, 3) "
            "OR line_amount::NUMERIC <> round(line_amount::NUMERIC, 3) "
            "OR line_amount::NUMERIC <> quantity::INTEGER * unit_price::NUMERIC"
        )
        if cursor.fetchone()[0]:
            raise LoadValidationError("Staging monetary precision or amount is invalid")
        cursor.execute(
            "SELECT COUNT(*) FROM ("
            "SELECT invoice_number FROM stage_retail GROUP BY invoice_number "
            "HAVING COUNT(DISTINCT customer_key) > 1 "
            "OR (BOOL_OR(customer_key IS NULL) AND BOOL_OR(customer_key IS NOT NULL)) "
            "OR COUNT(DISTINCT country) > 1 "
            "OR COUNT(DISTINCT has_cancellation_prefix) > 1"
            ") conflicts"
        )
        if cursor.fetchone()[0]:
            raise LoadValidationError("Invoice-level attributes conflict in staging")
        cursor.execute(
            "SELECT COUNT(*) FROM ("
            "SELECT stock_code FROM stage_retail GROUP BY stock_code "
            "HAVING COUNT(DISTINCT is_administrative_candidate) > 1"
            ") conflicts"
        )
        if cursor.fetchone()[0]:
            raise LoadValidationError("Product administrative flags conflict in staging")


def load_customers(connection: PGConnection) -> int:
    """Insert distinct non-null HMAC identifiers only."""

    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO datarefine.customers (customer_key) "
            "SELECT DISTINCT customer_key FROM stage_retail WHERE customer_key IS NOT NULL"
        )
        return cursor.rowcount


def load_products(connection: PGConnection) -> int:
    """Choose a reference only for one non-placeholder observed description."""

    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO datarefine.products "
            "(stock_code, reference_description, is_administrative_candidate) "
            "SELECT stock_code, "
            "CASE WHEN COUNT(DISTINCT description) FILTER "
            "(WHERE description IS NOT NULL AND is_placeholder_description::BOOLEAN = false) = 1 "
            "THEN MIN(description) FILTER "
            "(WHERE description IS NOT NULL AND is_placeholder_description::BOOLEAN = false) "
            "ELSE NULL END, "
            "BOOL_OR(is_administrative_candidate::BOOLEAN) "
            "FROM stage_retail GROUP BY stock_code"
        )
        return cursor.rowcount


def load_invoices(connection: PGConnection) -> int:
    """Insert already validated invoice attributes, including nullable customers."""

    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO datarefine.invoices "
            "(invoice_number, customer_key, country, has_cancellation_prefix) "
            "SELECT DISTINCT invoice_number, customer_key, country, "
            "has_cancellation_prefix::BOOLEAN FROM stage_retail"
        )
        return cursor.rowcount


def validate_dimension_relationships(connection: PGConnection) -> None:
    """Check staged foreign keys before loading transaction lines."""

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) FROM stage_retail s "
            "LEFT JOIN datarefine.invoices i ON i.invoice_number = s.invoice_number "
            "LEFT JOIN datarefine.products p ON p.stock_code = s.stock_code "
            "LEFT JOIN datarefine.customers c ON c.customer_key = s.customer_key "
            "WHERE i.invoice_number IS NULL OR p.stock_code IS NULL "
            "OR (s.customer_key IS NOT NULL AND c.customer_key IS NULL)"
        )
        if cursor.fetchone()[0]:
            raise LoadValidationError("Staged dimension relationships are invalid")


def load_transaction_items(connection: PGConnection, run_id: str) -> int:
    """Bulk insert all line fields from staging without further cleaning."""

    columns = (
        "transaction_line_id", "source_row_number", "invoice_number",
        "stock_code", "invoice_date", "description", "quantity", "unit_price",
        "line_amount", "transaction_type", "missing_customer",
        "missing_description", "description_imputed", "is_placeholder_description",
        "is_exact_duplicate", "has_cancellation_prefix", "has_negative_quantity",
        "has_zero_quantity", "has_zero_price", "has_negative_price",
        "is_quantity_outlier", "is_price_outlier", "is_administrative_candidate",
        "pipeline_run_id",
    )
    expressions = (
        "transaction_line_id", "source_row_number::BIGINT", "invoice_number",
        "stock_code", "invoice_date::TIMESTAMP", "description",
        "quantity::INTEGER", "unit_price::NUMERIC(18,3)",
        "line_amount::NUMERIC(18,3)", "transaction_type",
        *(f"{name}::BOOLEAN" for name in columns[10:-1]),
        "%s",
    )
    if len(columns) != len(expressions):
        raise LoadValidationError("Transaction item mapping is incomplete")
    with connection.cursor() as cursor:
        query = sql.SQL("INSERT INTO datarefine.transaction_items ({}) SELECT {} FROM stage_retail").format(
            sql.SQL(", ").join(sql.Identifier(name) for name in columns),
            sql.SQL(", ").join(sql.SQL(value) for value in expressions),
        )
        cursor.execute(query, (run_id,))
        return cursor.rowcount
