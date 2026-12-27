# DataRefine SQL Findings

## Executive summary

Gross candidate sales were £20,047,619.440; observed cancellation value was £1,527,041.430; net candidate sales were £18,520,578.010. Across 39,513 qualifying invoices, average order value was £507.368. These are candidate operational measures, not audited revenue.

## Analytical scope and metric definitions

All 1,067,371 loaded lines remain in the signed bridge. Sale candidates with positive amounts form gross candidate sales. Negative cancellation candidates form cancellation value. Exact repeats remain under the `flag` policy. Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue. See `docs/BUSINESS_METRICS.md` for denominators and exclusions.

## Monthly sales performance

Highest complete month by gross candidate sales: 2011-11-01 (£1,456,671.430). First and last observation months are flagged partial.

## Country performance

- United Kingdom: £17,179,301.330 gross candidate sales (85.69% of total).
- EIRE: £625,298.080 gross candidate sales (3.12% of total).
- Netherlands: £549,952.660 gross candidate sales (2.74% of total).
- Germany: £387,426.050 gross candidate sales (1.93% of total).
- France: £315,336.350 gross candidate sales (1.57% of total).

## Product performance

- 22423: £344,563.250 gross candidate sales; 27,577 units.
- 85123A: £263,109.670 gross candidate sales; 96,147 units.
- 85099B: £183,454.830 gross candidate sales; 98,349 units.
- 23843: £168,469.600 gross candidate sales; 80,995 units.
- 47566: £149,187.050 gross candidate sales; 28,378 units.

## Customer contribution

- top_1_pct: 59 customers, 32.02% of identifiable-customer gross.
- next_9_pct: 527 customers, 31.82% of identifiable-customer gross.
- remaining_90_pct: 5,266 customers, 36.16% of identifiable-customer gross.

## Month-over-month growth

Strongest comparable gross growth: 2011-05-01 (43.52% if applicable).
Weakest comparable gross growth: 2011-01-01 (-43.39%).

## Product cancellation analysis

The ratio uses a minimum of 100 qualifying sold units. It compares observed cancellation-candidate units with sold units and is not a matched-return probability. Top observed ratios:
- 79323B: 102.06% (248 candidate cancelled units / 243 sold units).
- 23843: 100.00% (80,995 candidate cancelled units / 80,995 sold units).
- 20715: 100.00% (400 candidate cancelled units / 400 sold units).
- 23166: 95.46% (74,494 candidate cancelled units / 78,033 sold units).
- 72045D: 93.51% (504 candidate cancelled units / 539 sold units).

## RFM customer segmentation

- Champions: 1,328 identifiable purchasing customers.
- At-risk customers: 1,312 identifiable purchasing customers.
- Inactive customers: 1,033 identifiable purchasing customers.
- Loyal customers: 842 identifiable purchasing customers.
- Potential loyalists: 757 identifiable purchasing customers.
- Other customers: 580 identifiable purchasing customers.

## Product sales concentration

Among 4,873 products with qualifying sales, the first 284, 1,035, and 1,695 products reached 50%, 80%, and 90% of gross candidate sales, respectively.

## Duplicate-policy sensitivity

Removing 34,335 flagged exact repeated lines would change gross candidate sales from £20,047,619.440 to £19,582,277.830, cancellation value from £1,527,041.430 to £1,462,424.180, and net candidate sales from £18,520,578.010 to £18,119,853.650. Repeated rows may be legitimate.

## Financial bridge and data quality limitations

Gross minus cancellation plus other signed classifications equals the complete signed transaction amount: £20,047,619.440 − £1,527,041.430 + £766,672.558 = £19,287,250.568. Other classifications include ambiguous events, negative-price adjustments, and zero-price events. Missing customer IDs are excluded only from customer measures. Outliers remain included. Cancellations are not matched to original sales; first and last months are partial. Product descriptions can be uncertain.

- ambiguous_event: 6,050 lines; signed amount £925,348.698.
- cancellation_candidate: 19,493 lines; signed amount -£1,527,041.430.
- negative_price_adjustment: 5 lines; signed amount -£158,676.140.
- sale_candidate: 1,035,621 lines; signed amount £20,047,619.440.
- zero_price_event: 6,202 lines; signed amount £0.000.

## Query performance

- 01_monthly_sales_performance: 1.860 seconds.
- 02_country_performance: 1.998 seconds.
- 03_product_performance: 5.240 seconds.
- 04_customer_contribution: 1.003 seconds.
- 05_monthly_growth: 0.232 seconds.
- 06_product_cancellation_analysis: 4.706 seconds.
- 07_customer_rfm_segmentation: 0.922 seconds.
- 08_product_sales_concentration: 0.209 seconds.

- EXPLAIN 01_monthly_sales_performance: 2041.6 ms execution; operators include Merge Join, Sort, Result, ProjectSet, Limit, Index Only Scan, Aggregate, Gather Merge, Hash Join, Seq Scan, Hash.
- EXPLAIN 03_product_performance: 4894.4 ms execution; operators include Incremental Sort, WindowAgg, Sort, Subquery Scan, Aggregate, Merge Join, Index Scan.

Monthly aggregation scanned the full transaction population and hashed invoices; the planner also used index-only scans to locate date bounds. Product aggregation used index scans and a merge join. Estimated versus actual row counts for each operator are in `analysis_summary.json`. Full-population sequential scans can be appropriate; no index or configuration change was made.

## Business implications

The concentration, geographic, and monthly measures identify where to investigate operationally. Candidate cancellations and missing customer attribution limit direct revenue or retention conclusions. No causal explanation is inferred from these aggregates.
