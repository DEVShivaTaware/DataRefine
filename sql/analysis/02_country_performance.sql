-- Country is an invoice attribute; missing customer keys remain in sales.
WITH country_totals AS (
    SELECT i.country,
           COALESCE(SUM(t.line_amount) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0), 0) AS gross_candidate_sales,
           COALESCE(-SUM(t.line_amount) FILTER (WHERE t.transaction_type = 'cancellation_candidate' AND t.line_amount < 0), 0) AS cancellation_value,
           COUNT(DISTINCT t.invoice_number) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS qualifying_purchase_invoices,
           COUNT(DISTINCT i.customer_key) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS distinct_purchasing_customers
    FROM datarefine.transaction_items AS t
    JOIN datarefine.invoices AS i ON i.invoice_number = t.invoice_number
    GROUP BY i.country
), ranked AS (
    SELECT c.*, c.gross_candidate_sales - c.cancellation_value AS net_candidate_sales,
           c.gross_candidate_sales / NULLIF(c.qualifying_purchase_invoices, 0) AS average_order_value,
           100 * c.gross_candidate_sales / NULLIF(SUM(c.gross_candidate_sales) OVER (), 0) AS gross_contribution_pct,
           RANK() OVER (ORDER BY c.gross_candidate_sales DESC) AS country_rank
    FROM country_totals AS c
)
SELECT country, gross_candidate_sales, cancellation_value, qualifying_purchase_invoices,
       distinct_purchasing_customers, net_candidate_sales, average_order_value,
       gross_contribution_pct, country_rank FROM ranked
WHERE (%(top_n)s IS NULL OR country_rank <= %(top_n)s)
ORDER BY gross_candidate_sales DESC, country ASC;
