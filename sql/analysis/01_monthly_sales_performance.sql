-- Calendar-month candidate metrics; timestamps belong to lines, not invoices.
WITH bounds AS (
    SELECT MIN(invoice_date) AS first_seen, MAX(invoice_date) AS last_seen
    FROM datarefine.transaction_items
), months AS (
    SELECT generate_series(date_trunc('month', first_seen),
                           date_trunc('month', last_seen), interval '1 month')::date AS month_start,
           first_seen, last_seen
    FROM bounds
), monthly AS (
    SELECT date_trunc('month', t.invoice_date)::date AS month_start,
           SUM(t.line_amount) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS gross,
           -SUM(t.line_amount) FILTER (WHERE t.transaction_type = 'cancellation_candidate' AND t.line_amount < 0) AS cancellation,
           SUM(t.line_amount) AS signed_amount,
           COUNT(DISTINCT t.invoice_number) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS purchase_invoices,
           COUNT(DISTINCT i.customer_key) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS purchasing_customers,
           SUM(t.quantity) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS units_sold,
           -SUM(t.quantity) FILTER (WHERE t.transaction_type = 'cancellation_candidate' AND t.quantity < 0) AS cancelled_units
    FROM datarefine.transaction_items AS t
    JOIN datarefine.invoices AS i ON i.invoice_number = t.invoice_number
    GROUP BY 1
)
SELECT m.month_start, (m.month_start = date_trunc('month', m.first_seen)::date
        OR m.month_start = date_trunc('month', m.last_seen)::date) AS is_partial_month,
       COALESCE(a.gross, 0) AS gross_candidate_sales,
       COALESCE(a.cancellation, 0) AS cancellation_value,
       COALESCE(a.gross, 0) - COALESCE(a.cancellation, 0) AS net_candidate_sales,
       COALESCE(a.signed_amount, 0) AS total_signed_transaction_amount,
       COALESCE(a.purchase_invoices, 0) AS qualifying_purchase_invoices,
       COALESCE(a.purchasing_customers, 0) AS distinct_purchasing_customers,
       COALESCE(a.units_sold, 0) AS units_sold,
       COALESCE(a.cancelled_units, 0) AS cancelled_units,
       COALESCE(a.gross, 0) / NULLIF(a.purchase_invoices, 0) AS average_order_value
FROM months AS m LEFT JOIN monthly AS a USING (month_start)
ORDER BY m.month_start;
