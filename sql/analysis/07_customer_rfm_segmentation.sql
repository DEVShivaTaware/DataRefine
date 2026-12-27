-- CUME_DIST gives equal observed values equal scores; output contains segments only.
WITH reference AS (
    SELECT MAX(invoice_date)::date + 1 AS reference_date FROM datarefine.transaction_items
), per_customer AS (
    SELECT i.customer_key, r.reference_date,
           r.reference_date - MAX(t.invoice_date)::date AS recency_days,
           COUNT(DISTINCT t.invoice_number) AS frequency,
           SUM(t.line_amount) AS monetary
    FROM datarefine.transaction_items AS t
    JOIN datarefine.invoices AS i ON i.invoice_number = t.invoice_number
    CROSS JOIN reference AS r
    WHERE i.customer_key IS NOT NULL AND t.transaction_type = 'sale_candidate' AND t.line_amount > 0
    GROUP BY i.customer_key, r.reference_date
), scored AS (
    SELECT customer_key, reference_date, recency_days, frequency, monetary,
           GREATEST(1, 6 - CEIL(5 * CUME_DIST() OVER (ORDER BY recency_days)))::integer AS r_score,
           CEIL(5 * CUME_DIST() OVER (ORDER BY frequency))::integer AS f_score,
           CEIL(5 * CUME_DIST() OVER (ORDER BY monetary))::integer AS m_score
    FROM per_customer
), segments AS (
    SELECT reference_date, recency_days, frequency, monetary, r_score, f_score, m_score,
           CASE WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
                WHEN f_score >= 4 AND r_score >= 3 THEN 'Loyal customers'
                WHEN r_score >= 4 AND f_score BETWEEN 2 AND 3 THEN 'Potential loyalists'
                WHEN r_score >= 4 AND f_score = 1 THEN 'New or recent customers'
                WHEN r_score <= 2 AND (f_score >= 3 OR m_score >= 3) THEN 'At-risk customers'
                WHEN r_score <= 2 THEN 'Inactive customers'
                ELSE 'Other customers' END AS segment
    FROM scored
)
SELECT segment, MIN(reference_date) AS reference_date, COUNT(*) AS customer_count,
       MIN(recency_days) AS min_recency_days, MAX(recency_days) AS max_recency_days,
       SUM(frequency) AS total_purchase_invoices, SUM(monetary) AS gross_candidate_sales,
       SUM(monetary) / NULLIF(COUNT(*), 0) AS average_customer_monetary
FROM segments GROUP BY segment ORDER BY customer_count DESC, segment;
