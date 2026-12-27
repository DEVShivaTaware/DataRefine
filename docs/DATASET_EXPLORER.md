# Dataset Explorer

Unit price and signed line amount use GBP (£). CSV exports retain numeric decimal fields without currency symbols.

Run `.\.venv\Scripts\python.exe -m datarefine gui` from the project root and choose Dataset Explorer. Start the existing local database first. The page verifies the completed database load against the local reconciliation report and pipeline manifest. Refresh returns to the first page with the current filters. Overview remains usable with valid reports when PostgreSQL is unavailable.

## Inspecting rows

1. Search invoice, stock code, description or country with a literal, case-insensitive substring. Text inputs accept up to 96 printable characters. A 400 ms pause starts a query.
2. Open Filters for exact case-sensitive invoice and stock codes, description and country substrings, inclusive YYYY-MM-DD dates, a classification and eight quality or sign flags. Conditions combine with AND. Missing describes unresolved blanks. Imputed identifies recovered values. Reset clears filters and restores source ordering.
3. Choose 25, 50 or 100 rows. Click a heading to sort and again to reverse. Quality summarizes multiple flags and has no sort key. Drag heading dividers to resize. Use Columns to change visibility and the horizontal scrollbar to reach later fields.
4. Select a row or use arrow keys and Enter to inspect the source row number, normalized or recovered description, classification and flag explanations. Escape closes details. Dashes denote missing data or no displayed flags. The original workbook text is not reconstructed. See [cleaning policy](CLEANING_POLICY.md).
5. Export page uses the platform save dialog. It includes **all approved columns**, even hidden ones, for just the current page, at most 100 rows. Choose a private local CSV outside the checkout. Confirm existing file replacement. The button shows written rows and allows cancellation until publication. Small exports may finish before a progress repaint.

## Query and privacy contract

The Python service checks the reconciliation file SHA-256 and compares processed checksum, audited row count and audit ID with the completed run in PostgreSQL. Load verification confirms metadata agreement. It cannot detect every in-place edit to a loaded row. Total lines come from the verified load. Filtered counts use COUNT(*) in the same repeatable-read snapshot as the first page. Navigation reuses that count for the identical query and load, assuming an immutable dataset. Refresh to recount.

The analyst connection has a five-second connect timeout. Read-only transactions set a ten-second timeout per statement. Only fixed columns of transaction_items and invoices enter the projection. No customer field or transaction hash is selected. SQL expressions and operators are allowlisted. All search terms, dates, cursor values, run IDs and limits are bound parameters. The GUI receives display values and flags only. Query failures have fixed messages.

Each page seeks beyond its last sort value and unique run-local source row. Previous seeks before the first tuple with reversed ordering and reverses the bounded result. Null descriptions sort as empty strings. Source ordering uses the existing unique run/source index. There is no OFFSET or random page jump. Requests invalidate older generations immediately. Two workers may finish ongoing reads, but stale results cannot publish. Shutdown waits for active operations. The reusable ListView creates visible rows and a small buffer.

The export worker freezes the current page, preserves Decimal strings and prefixes dangerous spreadsheet text with an apostrophe. Local path checks reject checkout destinations, links, junctions, UNC paths, alternate streams and non-CSV files. A temporary sibling is closed before publication. New files use a no-clobber hard link and confirmed replacements use atomic replacement after a metadata recheck. Use a trusted local directory on a filesystem supporting hard links. Concurrent hostile directory replacement cannot be ruled out. Keep exports and screenshots private.

## Windows observations

Single samples on the existing 1,067,371-line load, with no pipeline rerun. PostgreSQL execution times use EXPLAIN ANALYZE. Service timings include a new connection, metadata checks, applicable exact counts and row retrieval. Separate samples may have different cache conditions.

| Operation | Elapsed |
| --- | ---: |
| First 50 rows, PostgreSQL execution | 1.09 ms |
| Seek past source row 950,000, PostgreSQL | 51.8 ms |
| Exact invoice lookup, PostgreSQL | 0.18 ms |
| First page, service | 37.0 ms |
| Next / previous, service | 34.3 / 107.4 ms |
| UK negative quantities in January 2011, 692 matches | 163.4 ms |
| Search cherry, 3,537 matches, service | 806.8 ms |
| Descending amount sort, service | 431.1 ms |
| 100-row CSV write and publication | 7.48 ms |

Both source seeks used transaction_items_run_source_unique. Exact invoice used transaction_items_invoice_idx. Amount sorting used a parallel sort with sequential scans. Substring searches and broad exact counts can scan large populations. No indexes were added.

After Overview initialization, one navigation took 82 ms to deliver results and about 15 ms more to the next frame swap. The first frame is a rendering proxy and excludes the remaining fade. Keyboard search to results took about 1.22 seconds including debounce. A separate live session sampled 395 MiB summed resident memory across the application and children, including WebEngine. Shared pages can be counted more than once. This is neither peak nor Explorer-only memory.

See [GUI testing](GUI_TESTING.md) for regression results and scope.

