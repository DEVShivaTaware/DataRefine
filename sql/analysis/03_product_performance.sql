-- Exact stock codes are grouped independently; historical descriptions stay on lines.
WITH totals AS (
    SELECT p.stock_code, p.reference_description,
           COALESCE(SUM(t.line_amount) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0), 0) AS gross_candidate_sales,
           COALESCE(SUM(t.quantity) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0), 0) AS units_sold,
           COUNT(DISTINCT t.invoice_number) FILTER (WHERE t.transaction_type = 'sale_candidate' AND t.line_amount > 0) AS qualifying_invoice_count,
           COALESCE(-SUM(t.line_amount) FILTER (WHERE t.transaction_type = 'cancellation_candidate' AND t.line_amount < 0), 0) AS cancellation_value
    FROM datarefine.products AS p
    JOIN datarefine.transaction_items AS t ON t.stock_code = p.stock_code
    GROUP BY p.stock_code, p.reference_description
)
SELECT stock_code, reference_description, gross_candidate_sales, units_sold,
       qualifying_invoice_count, cancellation_value,
       gross_candidate_sales - cancellation_value AS net_candidate_sales,
       DENSE_RANK() OVER (ORDER BY gross_candidate_sales DESC) AS product_sales_rank
FROM totals
ORDER BY gross_candidate_sales DESC, stock_code ASC;
