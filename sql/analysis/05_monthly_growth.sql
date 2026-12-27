-- Compare complete adjacent calendar months only; net growth needs a positive base.
WITH monthly AS (
    SELECT date_trunc('month', invoice_date)::date AS month_start,
           COALESCE(SUM(line_amount) FILTER (WHERE transaction_type = 'sale_candidate' AND line_amount > 0), 0) AS gross,
           COALESCE(-SUM(line_amount) FILTER (WHERE transaction_type = 'cancellation_candidate' AND line_amount < 0), 0) AS cancellation
    FROM datarefine.transaction_items GROUP BY 1
), bounds AS (
    SELECT MIN(invoice_date) AS first_seen, MAX(invoice_date) AS last_seen FROM datarefine.transaction_items
), calendar AS (
    SELECT generate_series(date_trunc('month', first_seen), date_trunc('month', last_seen), interval '1 month')::date AS month_start,
           first_seen, last_seen FROM bounds
), sequenced AS (
    SELECT c.month_start,
           (c.month_start = date_trunc('month', c.first_seen)::date OR c.month_start = date_trunc('month', c.last_seen)::date) AS is_partial_month,
           COALESCE(m.gross, 0) AS gross_candidate_sales,
           COALESCE(m.gross, 0) - COALESCE(m.cancellation, 0) AS net_candidate_sales
    FROM calendar AS c LEFT JOIN monthly AS m USING (month_start)
), lagged AS (
    SELECT month_start, is_partial_month, gross_candidate_sales, net_candidate_sales,
           LAG(month_start) OVER (ORDER BY month_start) AS previous_month,
           LAG(is_partial_month) OVER (ORDER BY month_start) AS previous_partial,
           LAG(gross_candidate_sales) OVER (ORDER BY month_start) AS previous_gross,
           LAG(net_candidate_sales) OVER (ORDER BY month_start) AS previous_net
    FROM sequenced AS s
)
SELECT month_start, is_partial_month, gross_candidate_sales,
       previous_gross AS previous_gross_candidate_sales,
       gross_candidate_sales - previous_gross AS gross_absolute_change,
       CASE WHEN NOT is_partial_month AND NOT COALESCE(previous_partial, TRUE)
                 AND previous_gross > 0
            THEN 100 * (gross_candidate_sales - previous_gross) / previous_gross END AS gross_growth_pct,
       net_candidate_sales, previous_net AS previous_net_candidate_sales,
       net_candidate_sales - previous_net AS net_absolute_change,
       CASE WHEN NOT is_partial_month AND NOT COALESCE(previous_partial, TRUE)
                 AND previous_net > 0
            THEN 100 * (net_candidate_sales - previous_net) / previous_net END AS net_growth_pct,
       CASE WHEN previous_month IS NULL THEN 'no_previous_month'
            WHEN is_partial_month OR previous_partial THEN 'partial_period'
            WHEN previous_gross = 0 THEN 'zero_gross_base'
            ELSE 'comparable' END AS gross_growth_status,
       CASE WHEN previous_month IS NULL THEN 'no_previous_month'
            WHEN is_partial_month OR previous_partial THEN 'partial_period'
            WHEN previous_net <= 0 THEN 'nonpositive_net_base'
            ELSE 'comparable' END AS net_growth_status
FROM lagged ORDER BY month_start;
