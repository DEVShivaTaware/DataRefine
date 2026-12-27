-- Aggregate rank bands only; no customer key leaves this query.
WITH totals AS (
    SELECT i.customer_key,
           SUM(t.line_amount) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS gross,
           COALESCE(-SUM(t.line_amount) FILTER (WHERE t.transaction_type = 'cancellation_candidate' AND t.line_amount < 0), 0) AS cancellation,
           COUNT(DISTINCT t.invoice_number) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS purchases,
           MIN(t.invoice_date) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS first_purchase,
           MAX(t.invoice_date) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS last_purchase
    FROM datarefine.invoices AS i
    JOIN datarefine.transaction_items AS t ON t.invoice_number = i.invoice_number
    WHERE i.customer_key IS NOT NULL
    GROUP BY i.customer_key
), ranked AS (
    SELECT gross, cancellation, purchases, first_purchase, last_purchase,
           ROW_NUMBER() OVER (ORDER BY gross DESC, customer_key) AS private_rank,
           COUNT(*) OVER () AS total_customers
    FROM totals WHERE purchases > 0
), bands AS (
    SELECT CASE WHEN private_rank <= GREATEST(1, CEIL(total_customers * 0.01)) THEN 'top_1_pct'
                WHEN private_rank <= GREATEST(1, CEIL(total_customers * 0.10)) THEN 'next_9_pct'
                ELSE 'remaining_90_pct' END AS contribution_band,
           gross, cancellation, purchases, first_purchase, last_purchase,
           private_rank FROM ranked
)
SELECT contribution_band, COUNT(*) AS customer_count, MIN(private_rank) AS first_rank,
       MAX(private_rank) AS last_rank, SUM(gross) AS gross_candidate_sales,
       SUM(cancellation) AS cancellation_value, SUM(gross - cancellation) AS net_candidate_sales,
       SUM(purchases) AS qualifying_purchase_invoices,
       SUM(gross) / NULLIF(SUM(purchases), 0) AS average_order_value,
       MIN(first_purchase)::date AS earliest_first_purchase_date,
       MAX(last_purchase)::date AS latest_recent_purchase_date,
       100 * SUM(gross) / NULLIF(SUM(SUM(gross)) OVER (), 0) AS customer_gross_contribution_pct
FROM bands GROUP BY contribution_band
ORDER BY MIN(private_rank);
