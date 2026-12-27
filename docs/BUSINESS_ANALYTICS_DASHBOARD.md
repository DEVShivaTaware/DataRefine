# Business analytics in DataRefine

Run `.\.venv\Scripts\python.exe -m datarefine gui` from the project root.
Choose a destination under **Analytics**. The first visit loads all eight
SQL aggregates. Switch pages to explore the same verified snapshot.
The circular arrow checks the reports again. The lightning control
toggles reduced motion. The header identifies the processed data, database
load, analysis and last successful local refresh in UTC.

Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue.

## Working with the views

| Destination | Source CSVs in reports/analysis | Controls |
| --- | --- | --- |
| Sales Analytics | monthly_sales_performance, monthly_growth | Monthly combination chart, growth and financial bridge. Use the legend, zoom slider and reset. Search the table by year or month. |
| Product Analytics | product_performance, product_sales_concentration, product_cancellation_analysis | Switch gross, net or cancellation ranking and Top 5, 10 or 20. Search by code or reference text. Select a row for detail. |
| Customer Analytics | customer_rfm_segments, customer_contribution_summary | Compare RFM counts and contribution bands. Select a segment or cohort for aggregate details. |
| Geographical Analytics | country_performance | Switch ranking metric, Top N and concentration. Search or page through all markets. Select a country for invoice, buyer and order metrics. |

Each table uses its own search and clickable sort headers. A new ranking
metric selects the corresponding initial table sort. Top N restricts the
chart only. The Top 20 chart has a vertical slider. The legend controls
visible chart series. The table search and chart zoom leave the full-period
cards unchanged. Searching a country cannot produce a monthly country
series. The reports contain no country-by-month breakdown.

**Export CSV** saves the visible page of up to 25 rows. The file uses
GBP suffixes on money headers, unrounded numeric cells and plain-text
labels protected against spreadsheet formulas. Monthly exports retain
partial flags and growth status. Choose a local CSV outside the project.
Overwrite requires confirmation. The exporter checks destination identity
again before atomic publication. Cancel before publication to keep the
old file. Exports are unavailable during refresh, after failure or for an
empty table.

## Interpretation and checks

The following observations describe the verified local reports. The
application reads the figures at runtime.

### Sales

Gross measures positive sale candidates. Cancellation amount is the
magnitude of negative cancellation candidates. Their ratio is 7.62% of
gross. The financial bridge subtracts cancellations once and shows net
as a subtotal. Gross £20,047,619.440 less £1,527,041.430 gives net
£18,520,578.010. Other signed classifications add £766,672.558 to
reach £19,287,250.568 across 1,067,371 lines. Gross divided by 39,513
distinct qualifying purchase invoices gives £507.368 after display
rounding. Grouped invoice counts can overlap.

Asterisks identify partial boundary months. Gross growth compares the
change to the preceding positive gross base. No comparison is shown for a
missing predecessor, either partial period or a zero base. Net comparisons
also require a positive base. A gap or dash means unavailable. Scroll past
the table for the exact duplicate sensitivity. The actual flag policy
retains all lines. The exclusion scenario lowers gross by £465,341.610,
cancellations by £64,617.250 and net by £400,724.360.

### Products

All 5,304 observed codes are eligible for table search. Only 4,873 have
positive qualifying gross. The gross leader is identified by stock code.
A blank description indicates insufficient or conflicting reference text.
The Pareto graph samples exact cumulative points by rank and always
includes the first 50%, 80% and 90% crossings at ranks 284, 1,035 and
1,695. Validation walks every rank. The connecting line is for display.

The cancellation table includes 3,694 codes with at least 100 qualifying
sold units. Its ratio is 100 times candidate cancelled units divided by
sold units. A cancellation can relate to an earlier purchase outside the
period. Ratios above 100% are possible and do not estimate a verified
return probability. For other codes the supplied aggregates do not
establish cancelled units or a ratio.

### Customers and markets

The database contains 5,942 identifiable customers. Missing identifiers
remain missing on 243,007 lines. RFM covers 5,852 identifiable qualifying
buyers across six observed groups, with reference date 10 December 2011.
The RFM chart reports people. The contribution chart divides gross by
£17,376,362.560 from identifiable buyers only. The highest-ranked 59
account for 32.02%. Recency bounds, invoices, aggregate gross and mean
monetary values come from the segment output. Pseudonymization permits
linkage and does not imply anonymity. No identifiers or customer-specific
frequencies enter the dashboard.

Market share uses gross across all countries, including sales without
customer identification. The United Kingdom contributes £17,179,301.330
or 85.69%. The leading five markets account for 95.06% across the 43
original labels. Country rankings preserve labels such as EIRE. No
licensed local boundary mapping was established, so the page uses
rankings and a contribution chart.

## Refresh and limitations

The dashboard verifies the pipeline, analysis and visualization identities,
the cleaning audit and the database reconciliation report. It checks all
eight CSV schemas, hashes, counts, Decimal amounts, growth rules and
contribution denominators. Division checks allow an absolute difference
of 0.00000001 for PostgreSQL serialization. Amount totals must match
exactly. An absent or malformed file prevents first display. A failed
refresh retains the previous snapshot with a warning. Restore a consistent
report set and refresh. Local hashes establish consistency within the
trusted workspace and cannot authenticate a coordinated replacement.

The business pages issue no SQL and perform no transaction scans. Refresh
cannot establish whether a newer database load exists outside the last
published artifacts. The retail contract has fixed input limits and field
definitions. A future synchronization service can request the same
refresh after publishing a complete report generation. No watcher or
incremental loader runs here.

See [metric definitions](BUSINESS_METRICS.md), [architecture](GUI_ARCHITECTURE.md)
and [local benchmarks](GUI_TESTING.md#phase-15-observations).

## Isolated retail synchronization

A verified generation replaces sales, product, customer and country models together. Current chart instances receive new series after publication and respect reduced motion. The Windows test changed May and June growth on an already open chart. Transient interpolated labels are animation frames. Use settled KPIs and exact reports for reconciliation. See the [synchronization guide](REAL_TIME_SYNCHRONIZATION.md).
