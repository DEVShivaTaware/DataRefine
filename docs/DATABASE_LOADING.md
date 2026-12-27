# DataRefine Database Loading

## Scope and entry point

Run from PowerShell in the project root after cleaning, audit, and database setup:

```powershell
.\.venv\Scripts\python.exe scripts\load_database.py
```

The command loads only the current processed CSV if its SHA-256, source checksum, cleaning run ID, audit run ID, approved audit status, row counts, schema, lineage, flags, and exact monetary values reconcile. An unapproved, changed, or incomplete file is rejected before the writer changes application tables. The loader checks the five applied migration checksums without applying migrations itself.

## Transaction and staging

The writer obtains a PostgreSQL transaction advisory lock. A second loader cannot start a conflicting transaction. The writer creates `pg_temp.stage_retail` with all processed fields as text and `ON COMMIT DROP`, then streams the CSV through PostgreSQL `COPY FROM STDIN WITH CSV HEADER`. This preserves quoting, identifiers, and null fields. Migration `005_grant_temp_staging.sql` grants only database `TEMPORARY` to the writer; the analyst cannot access the session-local stage or create staging tables.

The stage is checked for row and distinct identifier counts, exact monetary scale and multiplication, invoice attribute consistency, and product administrative flag consistency. The writer inserts a `pipeline_runs` row with status `running`, loads dimensions, checks foreign-key relationships, loads all transaction items with set-based SQL, and reconciles the database with the stage and independent Python CSV aggregates. Only then does it mark the run `completed` and commit. Any error rolls back the stage, dimensions, transaction items, and in-transaction run status. A separate transaction records only a sanitized `failed` run when a loading attempt had begun. No partial application data is retained.

## Dimension rules

- `customers`: one row per distinct non-null, format-validated HMAC `customer_key`. No placeholder is created for missing identifiers.
- `products`: one row per exact `stock_code`. `reference_description` is set only when all non-placeholder, non-null descriptions observed for that code agree; otherwise it remains null. Historical descriptions remain on transaction lines. The administrative flag must be consistent for every line of a code.
- `invoices`: one row per exact `invoice_number`. The loader rejects multiple customer keys, mixed null and non-null customer keys, multiple countries, or conflicting cancellation flags within an invoice. Missing customer information remains null. Source timestamps stay on transaction lines because they are not always invoice-wide.

The loader performs no additional cleaning. It stores negative and zero quantities or prices, exact repeated source lines, all quality flags, and original source row positions as supplied by the approved processed CSV.

## Idempotency and replacement policy

A completed run is identified by source checksum, processed checksum, and duplicate policy. A repeated command still checks the audited CSV, stages it, and reconciles the existing database, then reports `already_loaded` without creating another successful run or duplicating dimensions or transaction lines. If a different processed dataset or policy is already loaded, the command fails. It never deletes, truncates, or silently replaces application data. Explicit replacement or incremental loading needs a later approved design.

## Independent checks and reporting

The loader compares actual table counts and distinct line IDs and source positions with the independently scanned CSV. It checks all foreign-key relationships, all quality-flag counts, classification counts, exact overall positive, negative, and signed line amounts, zero-amount row count, and signed totals by classification, country, and transaction year. A full relational-to-stage comparison checks every line field, including invoice customer/country and product administrative signals, for fidelity. All monetary comparisons use Python `Decimal` and PostgreSQL `NUMERIC`; they are **signed line amounts, not final revenue**.

It writes aggregate-only outputs to `reports/quality/database_load_summary.json`, `database_reconciliation.json`, and `database_load_report.md`. The summary includes measured phase durations, throughput for a new load, application table and index sizes, and total database size. Reports contain no customer-level rows or pseudonyms. If report publication fails after a successful database commit, rerun the command: its idempotent path verifies the committed data and repairs the reports.

The full processed dataset loaded in 167.135 seconds at 6,386.27 lines per second. The application tables occupied 271,589,376 bytes and their indexes 257,695,744 bytes immediately after the first load; total database size was 537,441,971 bytes. These are measurements from this local run and can change with PostgreSQL maintenance or another environment. The processed CSV contains 5,304 distinct stock codes after cleaning, while the earlier raw profile counted 5,305 code values before normalization.

## Security and troubleshooting

Normal loading uses `DB_WRITER_USER`, never the bootstrap superuser or migration owner. The writer has `SELECT`, `INSERT`, and `UPDATE` on application tables plus database `TEMPORARY`; it lacks `DELETE`, `TRUNCATE`, schema `CREATE`, and role administration. Passwords remain in the Git ignored `.env` and are never logged. The local `logs/database_load.log` stores aggregate outcomes and sanitized failure types.

If loading is rejected, check the audit status and output checksum, rerun `scripts/audit_dataset.py` when the processed dataset was intentionally regenerated, and confirm that `scripts/setup_database.py` has applied migration `005_grant_temp_staging.sql`. Check Docker health and free disk space for the temporary stage. A conflicting invoice, invalid monetary scale, or altered lineage requires correcting the upstream approved dataset and reauditing; do not bypass validation. Failed attempts leave no partial loaded data, but a sanitized failed run may remain for diagnosis.

## Isolated retail synchronization

The existing staging transaction, writer advisory lock and financial reconciliation run separately in each candidate database. Every changed CSV gets a complete load. A subsequent analyst query verifies actual row count, exact signed sum and that all lines belong to that load. A failed candidate cannot replace a verified database. See the [synchronization guide](REAL_TIME_SYNCHRONIZATION.md).
