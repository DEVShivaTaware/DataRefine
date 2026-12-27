# DataRefine Business Metric Definitions

These are exploratory candidate measures computed from the audited PostgreSQL transaction lines. Tax treatment, fulfillment state and matched returns are unknown.

Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue.

[UCI’s variable dictionary](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii) calls the unit price `UnitPrice`. The workbook uses `Price`. The same GBP unit applies to unit prices, line amounts, sums, order values and monetary differences. Percentages, ranks and transaction counts have no currency. Keep machine-readable numbers free of symbols. Use the shared `datarefine.currency` formatter and metadata for future reports.

## Populations and formulas

| Metric | Definition |
| --- | --- |
| Gross candidate sales | Sum of positive `line_amount` on `sale_candidate` lines. |
| Cancellation value | Absolute sum of negative `line_amount` on `cancellation_candidate` lines. |
| Net candidate sales | Gross candidate sales minus cancellation value. |
| Total signed transaction amount | Sum of `line_amount` across **all** loaded lines and classifications. |
| Qualifying purchase invoices | Distinct `invoice_number` with at least one positive `sale_candidate` line in the reporting group. An invoice appearing in two line-date months can count in each month; the same invoice counts once in the overall population. |
| Distinct purchasing customers | Distinct non-null invoice `customer_key` on qualifying purchase lines. Missing keys do not remove sales from other metrics. |
| Units sold | Sum of positive `quantity` on qualifying sale lines. |
| Cancelled units | Absolute sum of negative `quantity` on qualifying cancellation lines. |
| Average order value | Gross candidate sales divided by qualifying purchase invoices in that group. This is candidate gross per invoice, not a settled payment. |
| Cancellation ratio | Product cancellation-candidate units divided by qualifying sold units, times 100; only products meeting the configured minimum sold-unit count appear. It is not a matched-return probability and can exceed 100%. |
| Month-over-month growth | `(current − previous) / previous × 100`; shown only for adjacent complete calendar months with a positive previous value. Net growth is undefined when the previous net is zero or negative. |
| Customer recency | Days from the last qualifying purchase date to one day after the dataset's last observed line date; no system clock is used. |
| Customer frequency | Distinct qualifying purchase invoices for an identifiable customer. |
| Customer monetary value | That customer's gross candidate sales, before cancellation adjustment. |
| Product sales concentration | Each product's qualifying gross divided by overall qualifying gross; cumulative share uses gross descending with stock code as deterministic tie break. |

## Reading the saved results

The [country output](../reports/analysis/country_performance.csv) gives the UK share as 85.6924752657814817%, using £17,179,301.330 of £20,047,619.440 global gross. The [contribution bands](../reports/analysis/customer_contribution_summary.csv) use a smaller denominator of £17,376,362.560 from identifiable purchasers. The [RFM results](../reports/analysis/customer_rfm_segments.csv) cover those same 5,852 buyers and describe history, without predicting churn.

## Treatment decisions

- `sale_candidate` excludes administrative candidate stock codes by the cleaning precedence. Cancellations are classified before administrative-code screening, so qualifying cancellation candidates can contain such codes. No stored line is changed.
- The default `flag` duplicate policy retains exact repeated source rows. Reports include a separate sensitivity result that excludes flagged lines; repeats may be legitimate.
- Zero-price events, negative-price adjustments, and ambiguous events do not enter gross or cancellation value. They remain in the full signed bridge. Outliers are retained in their classified populations without clipping.
- A C-prefix event with conflicting quantity or price can be ambiguous. Cancellation candidates are not matched to original sales, so cancellation value and unit ratios do not establish confirmed returns.
- Missing customer keys are excluded from customer contribution and RFM only. Country, month, and product sales still include those lines.
- The first and last observed months are flagged partial. Growth from or into a partial month is suppressed; a zero prior month has undefined percentage growth.
- Country contribution uses overall gross candidate sales as denominator. Customer contribution bands use **identifiable-customer** gross only. Product percentages use overall qualifying gross. Counts of purchase invoices may overlap across months or product groups, so they should not be summed across those groups.
- Product reference descriptions are null when no single reliable non-placeholder description is supported. Stock code remains the product identity. Historical line descriptions are not overwritten.

## RFM scores and segments

The reproducible reference date is `MAX(invoice_date)::date + 1` from the loaded dataset. Each identifiable customer with at least one qualifying purchase appears once. SQL `CUME_DIST` assigns equal observed recency, frequency, or monetary values the same quintile-like score. Consequently, score groups can be uneven, especially when many customers have frequency one. Recency score 5 is most recent; frequency and monetary score 5 are highest.

Mutually exclusive rules are evaluated in order: Champions (`R,F,M ≥ 4`); Loyal customers (`F ≥ 4,R ≥ 3`); Potential loyalists (`R ≥ 4,F = 2–3`); New or recent customers (`R ≥ 4,F = 1`); At-risk customers (`R ≤ 2` and `F ≥ 3` or `M ≥ 3`); Inactive customers (`R ≤ 2`); otherwise Other customers. These descriptive groups are not validated predictions of future behavior. Only segment aggregates are published.

## Desktop interpretation

The [four retail dashboards](BUSINESS_ANALYTICS_DASHBOARD.md) use the
same SQL definitions. The sales cancellation amount ratio divides
cancellation value by gross. The product ratio divides candidate cancelled
units by qualifying sold units and only includes products reaching
100 sold units. These measures answer different questions. The duplicate
sensitivity displays simulated exclusion minus the actual flag population.
The geographic top-five share uses all gross candidate sales. Customer
cohort shares use identifiable-buyer gross. The two denominators differ.

## Financial bridge and stock-code normalization

Gross minus cancellation plus the signed amounts of every other classification must equal the total signed transaction amount. It is incorrect to require filtered gross or net to equal the full signed amount. The raw CSV contains 5,305 distinct `StockCode` strings, while the processed CSV has 5,304: raw values `47503J` and `47503J ` become the same `47503J` after documented edge trimming. No other code collision was observed, and no database merge rule changed the processed stock code.
