-- Observed cancellation-to-sales volume is not a matched-return probability.
WITH totals AS (
    SELECT p.stock_code, p.reference_description,
           COALESCE(SUM(t.quantity) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0), 0) AS qualifying_units_sold,
           COALESCE(-SUM(t.quantity) FILTER (WHERE t.transaction_type = 'cancellation_candidate' AND t.quantity < 0), 0) AS cancellation_candidate_units,
           COUNT(DISTINCT t.invoice_number) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS qualifying_purchase_invoices,
           COUNT(DISTINCT t.invoice_number) FILTER (WHERE t.transaction_type = 'cancellation_candidate' AND t.line_amount < 0) AS cancellation_candidate_invoices,
           COALESCE(-SUM(t.line_amount) FILTER (WHERE t.transaction_type = 'cancellation_candidate' AND t.line_amount < 0), 0) AS cancellation_value,
           COUNT(*) FILTER (WHERE t.transaction_type = 'ambiguous_event' AND t.has_cancellation_prefix) AS ambiguous_c_prefix_lines
    FROM datarefine.products AS p
    JOIN datarefine.transaction_items AS t ON t.stock_code = p.stock_code
    GROUP BY p.stock_code, p.reference_description
)
SELECT stock_code, reference_description, qualifying_units_sold,
       cancellation_candidate_units, qualifying_purchase_invoices,
       cancellation_candidate_invoices, cancellation_value, ambiguous_c_prefix_lines,
       100 * cancellation_candidate_units::numeric / NULLIF(qualifying_units_sold, 0) AS cancellation_to_sales_unit_pct
FROM totals WHERE qualifying_units_sold >= %(min_sales_units)s
ORDER BY cancellation_to_sales_unit_pct DESC NULLS LAST, cancellation_candidate_units DESC, stock_code;
