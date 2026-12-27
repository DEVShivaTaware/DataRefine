-- Deterministic stock-code tie break; thresholds use the first cumulative crossing.
WITH product_sales AS (
    SELECT stock_code, SUM(line_amount) AS gross_candidate_sales
    FROM datarefine.transaction_items
    WHERE transaction_type = 'sale_candidate' AND line_amount > 0
    GROUP BY stock_code
), ranked AS (
    SELECT stock_code, gross_candidate_sales,
           ROW_NUMBER() OVER (ORDER BY gross_candidate_sales DESC, stock_code) AS product_sales_rank,
           SUM(gross_candidate_sales) OVER () AS all_gross,
           SUM(gross_candidate_sales) OVER (ORDER BY gross_candidate_sales DESC, stock_code ROWS UNBOUNDED PRECEDING) AS cumulative_sales_amount
    FROM product_sales
), contributions AS (
    SELECT stock_code, product_sales_rank, gross_candidate_sales, cumulative_sales_amount,
           100 * gross_candidate_sales / NULLIF(all_gross, 0) AS individual_sales_contribution_pct,
           100 * cumulative_sales_amount / NULLIF(all_gross, 0) AS cumulative_sales_contribution_pct,
           all_gross
    FROM ranked
)
SELECT stock_code, product_sales_rank, gross_candidate_sales,
       individual_sales_contribution_pct, cumulative_sales_amount,
       cumulative_sales_contribution_pct,
       MIN(product_sales_rank) FILTER (WHERE cumulative_sales_amount >= all_gross * 0.5) OVER () AS products_to_50_pct,
       MIN(product_sales_rank) FILTER (WHERE cumulative_sales_amount >= all_gross * 0.8) OVER () AS products_to_80_pct,
       MIN(product_sales_rank) FILTER (WHERE cumulative_sales_amount >= all_gross * 0.9) OVER () AS products_to_90_pct
FROM contributions ORDER BY product_sales_rank;
