# Database Explorer

Start the native application with `.\.venv\Scripts\python.exe -m datarefine gui` and choose Database Explorer. Inspect again opens a new analyst connection. The timestamp belongs to that inspection. Changing destinations reuses the last snapshot. A failed inspection leaves an earlier snapshot visibly marked and disables new queries.

## Reading the catalog

Overview shows the PostgreSQL server version, database and schema, database size and counts for the approved retail relations. Database size covers the entire database. The storage bars compare pg_table_size (including TOAST) with pg_indexes_size. Hover for the split. The total is pg_total_relation_size. Storage and planner estimates can change independently of the dataset.

Tables searches relation names. Pick a relation to inspect its columns, indexes and constraints. Estimated rows come from pg_class.reltuples. A negative estimate means unavailable. Exact rows refer to the last verified load. Opening this page never scans the fact table to count it.

Preview reads 25 rows plus one lookahead. Apply searches the approved projection literally, including percent and underscore. Key ordering reverses the unique invoice number, stock code or source row within the selected load. Inspection stops after 40 pages, so the largest offset is 975. Use Dataset Explorer for deeper keyset navigation. Customers and pipeline_runs expose schema and summaries only. Schema labels such as customer_key identify columns, never their contents. There is no raw table export.

Relationships draws validated foreign keys from pg_constraint and pg_attribute. The four current edges connect lines to invoices, products and pipeline runs, and invoices to customers. A line requires exactly one of each parent. An invoice may lack a customer. Select a heading to highlight its links, scroll inside a card for more columns, drag the canvas to pan, use zoom or reset, or read the relationship list underneath. The layout targets these five retail tables and single-column foreign keys. Future schema adapters need their own reviewed projections and layouts.

## Restricted SQL workspace

Choose a question, review its SQL and select Execute. The SQL is plain read-only text. The eight UTF-8 query files are pinned by SHA-256 after newline normalization. Review intentional query changes and update the pins together with the output schemas and tests. The only extra SQL is a fixed result cap. No editor, arbitrary SQL, query history or server-side file operations are available.

| Template | Interpretation |
| --- | --- |
| Monthly performance | Calendar line dates, gross candidate purchases, cancellation value, net and signed amount. Check partial months. |
| Country | Invoice country and gross share. Missing customers remain in sales. |
| Product | Exact code rank by gross value. The reference description can differ from historical line descriptions. |
| Customer contribution | Aggregate rank bands, qualifying invoices and gross shares. No customer rows. |
| Growth | Adjacent comparable months. A nonpositive net base makes percentage growth unsuitable. |
| Product cancellation | Candidate cancellation units relative to qualifying units, with a 100-unit sales threshold. This does not match individual returns. |
| RFM | Recency, frequency and monetary segments with tied values sharing scores. |
| Concentration | Cumulative gross share and product counts at the first crossings of 50%, 80% and 90%. |

See [metric definitions](BUSINESS_METRICS.md). Candidate sales and cancellations are analytical classifications, not audited revenue. Amounts are pounds sterling. Numeric export preserves the returned decimal strings. Execute reads at most 101 result rows, shows up to 100 and marks capped results. Export rows writes only the displayed aggregate rows. Open Reports → Business analytics for previously published CSVs.

## Verification and limits

The existing analyst connection runs a read-only repeatable-read transaction with a 20-second per-statement timeout and pg_catalog search path. The templates qualify retail relations. DB-API values are bound and dynamic identifiers come from fixed projections. The application checks returned projections and rejects unexpected row counts. Cancel requests libpq interruption on a separate worker. A connection attempt can still take up to five seconds. Obsolete deliveries are discarded.

Reconciliation compares the last completed load's source, processed hash, run, audit, row count and signed Decimal amount with the pipeline and hashed reconciliation report. The panel shows prior verified totals and the time of that verification. It does not independently audit every stored line on refresh. A mismatch blocks row previews and template execution. No schema change, grant or migration is required.

[Benchmarks and limitations](GUI_PERFORMANCE_OPTIMIZATION.md) • [Report Center](REPORT_CENTER.md)

