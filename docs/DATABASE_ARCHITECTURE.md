# DataRefine PostgreSQL Architecture

## Scope and relationships

PostgreSQL 17 runs in an isolated Docker Compose network with only `127.0.0.1` published on the configurable host port. A persistent named volume holds the cluster. The dedicated `datarefine` schema contains five application tables and a separate migration history table. The approved Phase 4.5 loader now populates the application tables; see `DATABASE_LOADING.md` for its transaction and reconciliation rules.

```mermaid
erDiagram
    customers o|--o{ invoices : "customer_key nullable"
    invoices ||--o{ transaction_items : "invoice_number"
    products ||--o{ transaction_items : "stock_code"
    pipeline_runs ||--o{ transaction_items : "pipeline_run_id"
    customers {
        text customer_key PK
        timestamptz created_at
    }
    products {
        text stock_code PK
        text reference_description
        boolean is_administrative_candidate
        timestamptz created_at
    }
    invoices {
        text invoice_number PK
        text customer_key FK
        text country
        boolean has_cancellation_prefix
        timestamptz created_at
    }
    pipeline_runs {
        text run_id PK
        text source_checksum
        text processed_checksum
        text audit_run_id
        text duplicate_policy
        timestamptz started_at
        timestamptz completed_at
        text status
        bigint input_row_count
        bigint loaded_row_count
        bigint rejected_row_count
        bigint removed_row_count
        numeric signed_line_amount
    }
    transaction_items {
        text transaction_line_id PK
        bigint source_row_number
        text invoice_number FK
        text stock_code FK
        timestamp invoice_date
        integer quantity
        numeric unit_price
        numeric line_amount
        text pipeline_run_id FK
    }
```

`transaction_line_id` is the SHA-256 of the verified source checksum and original row position. It distinguishes exact repeated source rows and gives each line a stable key. `Invoice` plus `StockCode` is not unique. Missing customer IDs produce no `customers` row; `invoices.customer_key` remains nullable. Transaction-level `missing_customer` remains in the line table for source-quality analysis. The invoice-level customer, country, and cancellation marker were consistent across the current dataset. Invoice timestamps were **not** consistently invoice-wide (3,371 lines differ from their invoice's first observed time), so timestamps remain on transaction lines only.

`products.reference_description` is nullable because one stock code can have multiple observed descriptions. Each historical description remains in `transaction_items.description`. The transaction table includes the processed line fields except `customer_key` and `country`, which are represented through `invoices`; it adds `pipeline_run_id` to identify the load. This is valid for the current source because both invoice-level values were consistent across its lines. The source `Customer ID` is never stored.

## Types and constraints

The current processed CSV has at most five integer digits and three decimal places in `unit_price`, six integer digits and three decimal places in `line_amount`, and five digits in `quantity`. Both monetary columns use `NUMERIC(18,3)` to preserve the observed scale exactly with headroom; no floating-point financial type is used. `quantity` is `INTEGER`, source row number and pipeline counts are `BIGINT`. Source invoice times use `TIMESTAMP(6) WITHOUT TIME ZONE`; system timestamps use `TIMESTAMPTZ`. A future source with more than three monetary decimal places requires a reviewed migration before loading.

Primary and foreign keys enforce relationships. Source row numbers are positive and unique within a pipeline run. HMAC keys and checksums have lowercase hex format checks. `transaction_type`, duplicate policy, and run status have documented allowed values. The line table checks `line_amount = quantity * unit_price` and basic flag consistency. Negative and zero quantities and prices, exact repeated lines, and nullable invoice customers are allowed. Completed runs require all counts, checksums, completion time, and exact count reconciliation; pending or failed runs can leave these values null. No unique constraint combines invoice and stock code.

## Indexes

Primary keys already index customer keys, stock codes, invoice numbers, run IDs, and transaction line IDs. The explicit indexes are:

| Index | Purpose |
| --- | --- |
| `transaction_items_invoice_idx` | Fetch lines for an invoice. |
| `transaction_items_stock_idx` | Product-line analysis. |
| `transaction_items_date_idx` | Time ranges and trends. |
| `transaction_items_run_idx` | Reconcile a pipeline run's lines. |
| `transaction_items_type_idx` | Candidate event filters. |
| `invoices_customer_idx` | Customer-to-invoice lookup. |
| `invoices_country_idx` | Country-based invoice analysis. |

These are starting indexes; later query plans should guide additions or removal.

## Roles and credentials

The Docker bootstrap superuser is used only for initial role and database-privilege setup and the versioned database-level temporary-staging grant. `DB_MIGRATION_USER` owns the application schema, tables, and migration history. It receives database-wide `CREATE` only while the initial migrations run; setup revokes that grant afterward. `DB_WRITER_USER` has schema `USAGE`, `SELECT`, `INSERT`, and `UPDATE` on the five application tables and database `TEMPORARY` for session-local staging. `DB_ANALYST_USER` has schema `USAGE` and `SELECT` on those tables, without staging access. Neither application role has `DELETE`, `TRUNCATE`, schema `CREATE`, role administration, or migration-history access. The isolated instance revokes default `PUBLIC` connection access to its application, `postgres`, and `template1` databases. Setup refuses to change an instance containing another connectable database.

`.env` holds local random passwords and the existing customer HMAC key; it is Git ignored. `scripts/setup_database.py` generates only absent database settings and never prints or overwrites existing credentials. `.env.example` contains placeholders. Losing an existing database password while keeping its volume requires an explicit recovery procedure; changing `.env` alone does not rotate PostgreSQL credentials. Back up the volume before any intentional reset or upgrade.

## Migrations and operation

The five numbered SQL files in `sql/migrations/` create the schema/history, tables, indexes, application permissions, and writer-only database `TEMPORARY` privilege. The Python runner applies each in a transaction, records its SHA-256 in `datarefine.schema_migrations`, skips unchanged applied files, and rejects modifications to an applied file. A new schema change belongs in a new numbered migration. Setup never drops application data or the named volume.

From PowerShell in the project root:

```powershell
.\.venv\Scripts\python.exe scripts\setup_database.py
```

If `docker` is not on `PATH`, the setup script finds a standard per-user Docker Desktop installation. To inspect or stop the service manually in that case:

```powershell
$docker = Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\resources\bin\docker.exe'
& $docker compose --env-file .env -f compose.yaml ps
& $docker compose --env-file .env -f compose.yaml stop postgres
```

`stop` leaves the named volume intact. `up -d postgres` starts the same service again. `down` also leaves the named volume unless `--volumes` is explicitly supplied; this project does not use that option. The published host port defaults to 5432 and can be changed with `POSTGRES_PORT` if it is already occupied. Connections must use the configured loopback host.

If setup fails, inspect `logs/database_setup.log` for a sanitized failure type. Check that Docker Desktop is running with Linux containers, that the selected local port is free, and that `.env` contains non-placeholder credentials. A previously initialized volume retains its original bootstrap password; setup does not overwrite it. Migration checksums must not be edited after application. Use a new migration for changes.

## Phase 17 desktop inspection

[Database Explorer](DATABASE_EXPLORER.md) uses the existing analyst login and transaction factory. Catalog searches are limited to the five approved relations in datarefine. The migration ledger is excluded. The inspection checks SELECT and rejects write privileges. The analyst has underlying read access to protected columns for the existing analytical SQL. Customer privacy therefore also depends on the fixed reviewed templates and explicit projections. A general SQL editor would require a separate privacy boundary. No permissions, database objects or migrations changed.

## Isolated retail synchronization

Each candidate uses the same five migrations in a fresh loopback Compose service and private volume. A committed candidate remains invisible until the local pointer changes. The analyst adapter uses the selected generation's connection settings. There is no additional production table, role or migration. See the [synchronization guide](REAL_TIME_SYNCHRONIZATION.md).

## Generic tables in Phase 19

[Generic database storage](GENERIC_DATABASE_STORAGE.md) uses dedicated local services and versioned schemas. The retail schema, five migrations and grants remain independent. There is no generic migration or user-selected SQL on production.
