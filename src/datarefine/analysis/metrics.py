"""Definitions and independent SQL checks for candidate business metrics."""

from decimal import Decimal

BRIDGE_SQL = """
SELECT transaction_type, COUNT(*) AS line_count,
       COUNT(*) FILTER (WHERE is_exact_duplicate) AS flagged_duplicate_lines,
       SUM(line_amount) AS signed_amount,
       COALESCE(SUM(line_amount) FILTER (WHERE line_amount > 0), 0) AS positive_amount,
       COALESCE(SUM(line_amount) FILTER (WHERE line_amount < 0), 0) AS negative_amount,
       COALESCE(SUM(line_amount) FILTER (WHERE is_exact_duplicate), 0) AS duplicate_signed_amount,
       COALESCE(SUM(line_amount) FILTER (WHERE NOT is_exact_duplicate), 0) AS deduplicated_signed_amount,
       COALESCE(SUM(line_amount) FILTER (WHERE NOT is_exact_duplicate AND line_amount > 0), 0) AS deduplicated_positive_amount,
       COALESCE(SUM(line_amount) FILTER (WHERE NOT is_exact_duplicate AND line_amount < 0), 0) AS deduplicated_negative_amount
FROM datarefine.transaction_items GROUP BY transaction_type ORDER BY transaction_type
"""

ELIGIBLE_CUSTOMERS_SQL = """
SELECT COUNT(DISTINCT i.customer_key),
       COALESCE(SUM(t.line_amount), 0)
FROM datarefine.transaction_items AS t
JOIN datarefine.invoices AS i ON i.invoice_number = t.invoice_number
WHERE i.customer_key IS NOT NULL AND t.transaction_type = 'sale_candidate'
  AND t.line_amount > 0
"""

OVERALL_ORDERS_SQL = """
SELECT COUNT(DISTINCT invoice_number)
FROM datarefine.transaction_items
WHERE transaction_type = 'sale_candidate' AND line_amount > 0
"""


def as_decimal(value: object) -> Decimal:
    """Convert a database numeric or serialized numeric to exact Decimal."""

    return Decimal(str(value))


def bridge_totals(rows: list[dict]) -> dict[str, str | int]:
    """Summarize the SQL classification bridge without redefining populations."""

    by_type = {row["transaction_type"]: row for row in rows}
    sale = by_type.get("sale_candidate", {})
    cancellation = by_type.get("cancellation_candidate", {})
    gross = as_decimal(sale.get("positive_amount", 0))
    cancel = -as_decimal(cancellation.get("negative_amount", 0))
    signed = sum((as_decimal(row["signed_amount"]) for row in rows), Decimal(0))
    dedup_gross = as_decimal(sale.get("deduplicated_positive_amount", 0))
    dedup_cancel = -as_decimal(cancellation.get("deduplicated_negative_amount", 0))
    return {
        "gross_candidate_sales": str(gross),
        "cancellation_value": str(cancel),
        "net_candidate_sales": str(gross - cancel),
        "total_signed_transaction_amount": str(signed),
        "other_signed_amount": str(signed - gross + cancel),
        "without_flagged_duplicates_gross": str(dedup_gross),
        "without_flagged_duplicates_cancellation": str(dedup_cancel),
        "without_flagged_duplicates_net": str(dedup_gross - dedup_cancel),
        "flagged_duplicate_lines": sum(int(row["flagged_duplicate_lines"]) for row in rows),
    }
