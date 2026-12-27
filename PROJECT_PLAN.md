# DataRefine Project Plan

## Objective

Build a secure, reproducible ETL and analysis project using the UCI Online Retail II workbook. Each phase requires explicit user approval before work on the next phase begins.

## Phases and acceptance criteria

### Phase 0 — Project initialization (complete)

- Inspect the workspace and check Python, Git, and Docker availability.
- Add `AGENTS.md`, this plan, `.gitignore`, and an initial `README.md`.
- Initialize a local Git repository if needed and verify the created files.

**Accepted when:** the required files exist with the intended contents, the repository is local and valid, and missing prerequisites are reported.

### Phase 0.5 — Development environment setup (complete)

- Verify available Python runtimes and select a compatible version.
- Create the package and repository directories, pinned requirements, and an isolated virtual environment.
- Add environment-backed configuration, package metadata, Git exclusions, and setup documentation.
- Verify dependency integrity, imports, editable installation, tests, linting, and Jupyter kernel availability.

**Accepted when:** the required directory structure exists; dependencies are installed only in `.venv`; verification commands pass; and remaining prerequisites are documented.

### Phase 1 — Dataset acquisition and conversion (complete)

- Record the source URL, license or usage terms, download date, and file checksum.
- Acquire the original UCI Online Retail II Excel workbook without changing it.
- Build a Python 3.11+ script that validates the workbook and combines its worksheets into one CSV, preserving source values and recording row counts.

**Accepted when:** the original workbook remains intact; conversion is repeatable; worksheet and output row counts reconcile; malformed or unexpected input produces a clear error.

**Observed result:** The existing `online_retail_II.xlsx` workbook was reused. Its worksheets contain 525,461 and 541,910 records, and the validated UTF-8 CSV contains 1,067,371 records. The original workbook SHA-256 remained unchanged. See `reports/quality/dataset_metadata.json` and `docs/DATA_DICTIONARY.md` for execution details.

### Phase 2 — Data quality profiling (complete)

- Profile schema, types, missing values, duplicates, date ranges, and relevant transaction anomalies.
- Produce a reproducible report based on observed data.

**Accepted when:** profiling can run from the converted CSV and every reported count is traceable to the dataset.

**Observed result:** The reproducible chunked profiler validated the Phase 1 CSV checksum and row count, then reported structural, missing-value, duplicate, text, numerical, date, and retail-integrity measures. The 1,067,371-row run found 243,007 blank `Customer ID` fields, 4,382 blank `Description` fields, and 34,335 repeated rows after their first occurrence. The DataRefine-kernel notebook executed successfully, eight aggregate charts were generated, and `docs/DATA_QUALITY_ASSESSMENT.md` documents tentative cleaning strategies. See `reports/quality/quality_profile.json` and `reports/quality/quality_profile.md` for all measures and definitions. No source records were changed.

### Phase 3 — Cleaning and validation (complete)

- Define and document explicit cleaning rules, including treatment of cancellations, returns, missing customer IDs, and invalid quantities or prices.
- Preserve raw inputs, log every transformation and exclusion with counts, and validate outputs.
- Add tests for critical rules and edge cases.

**Accepted when:** input and output counts reconcile, no record changes silently, and critical tests pass.

**Observed result:** The modular, streaming cleaning engine validated the Phase 1 and Phase 2 source identity and processed all 1,067,371 rows under the default `flag` duplicate policy. It retained all rows, quarantined and removed none, flagged 34,335 exact duplicates, and recovered 3,140 of 4,382 blank descriptions. The original `Customer ID` column was replaced with deterministic HMAC keys for nonblank values; 243,007 missing customer IDs remained null. Processed and rejected outputs, structured operation metadata, and a flag-versus-remove financial comparison were generated from the full run. A second run with the same source, configuration, and key produced byte-identical processed and rejected CSVs. The cleaning notebook executed with all 12 code cells and no error outputs. Independent output reconciliation, 21 passing tests (one environmental symlink skip), Ruff, and `pip check` passed. See `docs/CLEANING_POLICY.md`, `docs/PROCESSED_DATA_DICTIONARY.md`, and `reports/quality/cleaning_operations.json`.

### Phase 3.5 — Centralized cleaning audit and data quality reporting (complete)

- Bind cleaning operation metadata to a specific run ID and output checksums.
- Independently profile processed and rejected files, verify original-row lineage and duplicate flags, and reconcile source positions and exact signed amounts.
- Publish a structured cleaning log, processed profile, before-and-after comparison, summary, and human-readable quality report.
- Test stale files, row gaps, overlapping exclusions, monetary mismatches, privacy, and atomic report publication.

**Accepted when:** all reports are derived from the associated cleaning run; row and financial reconciliations pass independently; failures publish no successful report; and tests, lint, and dependency checks pass.

**Observed result:** The full audit verified all 1,067,371 source rows against 1,067,371 processed rows, zero removals, and zero quarantines. Original-row duplicate flags, lineage IDs, source positions, and the exact signed line amount reconciled. The audit generated five aggregate reports bound to the cleaning run and output SHA-256 checksums. See `reports/quality/cleaning_summary.json` and `reports/quality/data_quality_report.md` for calculated indicators and limitations.

### Phase 4 — PostgreSQL infrastructure and schema (complete)

- Provide Docker Compose configuration for a pinned PostgreSQL 17 image with localhost-only access and a named persistent volume.
- Define migration owner, pipeline writer, and analyst roles with restricted permissions.
- Create the application schema, five empty relational tables, constraints, indexes, and checksum-verified migrations.
- Verify Docker health, role access, schema repeatability, and isolated integration tests.

**Accepted when:** setup and repeated setup succeed; the container is healthy; roles and migrations verify; all five application tables remain empty; and tests, lint, and dependency checks pass.

**Observed result:** Docker Desktop 29.10.2 with Compose v5.8.1 runs Linux containers. The `postgres:17.12-bookworm` service is healthy and bound to localhost. Four migrations created the `datarefine` schema and five empty application tables. Repeated setup skipped all four unchanged migrations. Isolated database tests verified constraints and restricted writer/analyst permissions; no processed dataset was loaded. See `docs/DATABASE_ARCHITECTURE.md`.

### Phase 4.5 — PostgreSQL data loading (complete)

- Validate audited processed CSV identity and use the pipeline writer role to load customers, products, invoices, transaction items, and run metadata.
- Reconcile loaded counts and exact monetary totals; document rerun behavior without silently dropping data.

**Accepted when:** a fresh environment can load the audited data, constraints hold, and reruns have documented, tested behavior.

**Observed result:** The audited 1,067,371 processed lines loaded atomically into PostgreSQL with 5,942 customers, 5,304 distinct processed stock codes, and 53,628 invoices. Migration 005 grants the restricted writer database `TEMPORARY` privilege for transaction-local staging. Full-field and exact monetary reconciliation passed with zero differences; the signed line amount is £19,287,250.568. Initial load took 167.135 seconds (6,386.27 lines/second). A repeat command verified the existing data and reported `already_loaded` without adding records. Isolated tests verified rollback and role boundaries. See `docs/DATABASE_LOADING.md` and the aggregate reports in `reports/quality/`.

### Phase 5 — SQL analysis (complete)

- Develop documented, reproducible SQL analyses of sales, products, customers, time trends, and returns, as supported by the data.
- Explain metric definitions and verify representative results against source data or independent calculations.

**Accepted when:** queries run successfully and reported results are reproducible and correctly qualified.

**Observed result:** Eight schema-qualified, read-only SQL queries ran under the analyst role against the audited 1,067,371-line load. Gross candidate sales, cancellation value, and net candidate sales were £20,047,619.440, £1,527,041.430, and £18,520,578.010 GBP. Monthly, country, and product populations reconciled to these values; the classification bridge reconciled to the full signed amount of £19,287,250.568. Customer and RFM results are aggregate-only. The query runner recorded execution durations and representative `EXPLAIN ANALYZE` plans. See `docs/BUSINESS_METRICS.md`, `sql/analysis/`, and `reports/analysis/` for definitions, SQL, outputs, and findings.

### Phase 6 — Visualizations and business insights (complete)

- Create a Jupyter notebook with Matplotlib and Seaborn visualizations based on verified analysis outputs.
- State practical insights, limitations, and data assumptions without inventing findings.

**Accepted when:** the notebook runs from a documented starting state and all charts and claims trace to computed results.

**Observed result:** Three business charts were generated as 300-DPI PNGs and SVGs from checksum-bound Phase 5 analytical outputs. The command validates audited database identity and exact analytical totals, then stages and publishes the charts, visualization manifest, one-page executive Markdown report, and one-page A4 PDF. The DataRefine-kernel notebook executed all code cells. The PDF and PNGs were visually inspected for readable labels and unclipped content. See `docs/VISUALIZATION.md`, `reports/charts/`, and `reports/analysis/executive_findings.md` for operation and findings.

### Phase 7 — Single-command pipeline automation (complete)

- Provide `python -m datarefine` with `run`, `doctor`, `status`, and read-only dry-run commands.
- Validate stage dependencies, input/output checksums, configuration and code identities, database idempotency, and final reconciliation.
- Record stage and orchestration run identities, durations, aggregate reports, sanitized failures, and a cross-platform execution lock.

**Accepted when:** one end-to-end orchestrated run and a warm repeat succeed; unchanged data and database identities reconcile; failure and lock behavior are tested; documentation and project checks pass.

**Observed result:** The first orchestration run completed in 100.090 seconds, reusing audited cleaning and database outputs while regenerating profiling, SQL analysis, and visualizations. The warm repeat completed in 22.323 seconds and reused every eligible artifact. Both reported 1,067,371 processed and loaded records, eight SQL outputs, three business charts, and passed financial reconciliation. The existing database load run ID and source/processed checksums were preserved. Phase 8 subsequently verified isolated cold-run performance. See `docs/PIPELINE_AUTOMATION.md` and `reports/pipeline/`.

### Phase 8 — Comprehensive testing, security hardening, and isolated reproducibility (complete)

- Audit code, data boundaries, database permissions, infrastructure, dependencies, secrets, privacy, and Git publication readiness.
- Add meaningful security, failure, numerical, concurrency, and isolated database regression tests.
- Run the complete suite with statement and branch coverage and perform an isolated complete cold-start reproduction.
- Document findings, remediation, limitations, testing, security architecture, and actual progress.

**Accepted when:** confirmed critical/high findings are remediated or documented, complete tests and static checks pass, production is preserved, and a fresh isolated run either meets the 30-minute target or identifies an exact blocker. GitHub publication remains a separate phase.

**Observed result:** 118 tests passed and two real Windows symlink tests skipped due to host restrictions; no tests failed. Pytest-only statement and branch coverage were 83.13% and 65.79%; instrumented warm production execution combined with tests reached 87.85% and 72.99%. Six concrete medium/low findings were remediated, including pip advisories, path trust, source identity, and partial-publication risks. The OSV audit reported zero known advisories across 131 installed packages after a virtual-environment pip update. Docker Scout image scanning remained unavailable without sign-in. A fresh isolated run completed all eleven stages in 661.123 seconds, with conversion and database setup included, meeting the 30-minute target. Production hashes, database run ID/count/amount, secrets, and container health were preserved. See `docs/SECURITY.md`, `docs/TESTING.md`, and `reports/quality/security_audit.md`.

### Phase 9 — GitHub documentation, CI, and publication preparation (local preparation)

- Rewrite the README as a verified portfolio landing page; add contribution, security-policy, changelog, portfolio, and publication-checklist documents.
- Prepare isolated GitHub Actions quality, PostgreSQL integration, and dependency-audit jobs plus monthly dependency updates.
- Review public artifacts, notebooks, secrets, repository size, attribution, license requirements, and local verification.

**Accepted when:** public documentation matches generated reports; workflow and dependency configuration validate locally; synthetic tests and local checks pass; publication blockers are recorded; no files are staged, committed, pushed, or released.

**Current state:** Documentation and workflow preparation are complete locally. The owner approved the MIT source-code license and supplied the 2026 copyright holder; the UCI dataset remains CC BY 4.0. At Phase 9, repository creation and hosted checks were still pending. See `docs/PUBLICATION_CHECKLIST.md` and `reports/quality/publication_readiness.json` for the local assessment.

### Phase 10 — Desktop foundation

The optional Windows Qt Quick viewer shares project paths and verified monthly
SQL outputs with the CLI. Overview is the only working page. The baseline
suite passed 118 tests and the expanded suite passed 121, both with two
Windows symlink skips. See [desktop architecture](docs/GUI_ARCHITECTURE.md).

### Phase 11 — Overview dashboard

Implemented responsive navigation, reusable Qt Quick components, reduced
motion, eight reconciled indicators, five charts and a system summary.
Background workers validate local reports and probe analyst connectivity.
Windows verification covered navigation, layout, chart interaction and
failure states. See [measurements and limitations](docs/GUI_TESTING.md).
At this milestone the other twelve pages were placeholders.

### Phase 12 — Dataset Explorer (complete)

Read-only analyst queries, deterministic keyset navigation, exact filtered
counts, virtualized rows, transaction details and bounded page exports were
verified locally. The suite passed 144 tests with two Windows symlink skips.
All ten sorting keys passed forward and backward navigation checks. No schema
changes or pipeline rerun were needed. See [usage and measurements](docs/DATASET_EXPLORER.md).
### Phase 13 — Data Profiling (complete)

Eight raw-data sections use a validated snapshot, reusable ECharts renderer,
and an explicit, deterministic distribution supplement. Observed whiskers
and all histogram populations reconcile. Windows verification covered compact
layouts, motion, missing reports, zoom and repeated navigation. The full
suite passed 174 tests with two existing symlink skips. See the
[profiling dashboard](docs/DATA_PROFILING_DASHBOARD.md) for definitions,
performance and limitations.

### Phase 14 — Data Cleaning and audit dashboard (complete)

The [eleven-section dashboard](docs/DATA_CLEANING_DASHBOARD.md) validates
the historical flag-policy run, compares populations and signed amounts,
shows privacy and lineage, and exports filtered aggregate audit steps.
The Windows suite passed 201 tests with two environmental symlink skips.
Native captures, performance observations and verification limits are
documented in [GUI testing](docs/GUI_TESTING.md#phase-14-observations).
### Phase 15 — Animated Business Analytics (complete)

Four read-only retail dashboards share a validated, replaceable snapshot.
Acceptance covers the eight SQL reports, exact GBP reconciliation, bounded
aggregate export, animated native views, isolated snapshot replacement
and production preservation. See the [dashboard guide](docs/BUSINESS_ANALYTICS_DASHBOARD.md)
and [testing evidence](docs/GUI_TESTING.md#phase-15-observations).

### Phase 16 — Live Pipeline Monitor (complete)

[Pipeline Monitor](docs/PIPELINE_MONITOR.md) shares the CLI engine, execution
lock and cache. Structured events, safe cancellation, bounded history and
verified dashboard refresh were exercised against a separate Docker project.
Profiling distributions now participate in verification and reuse.
See [GUI testing](docs/GUI_TESTING.md#phase-16-observations).

### Phase 16.5 — GUI memory optimization and stability (complete)

Bounded business table delegates, reduced duplicate readiness work and tested asynchronous response ordering. The Windows soak completed 30 minutes after warm-up with clean shutdown. Navigation stabilized after refresh testing. Small residual refresh growth remains under observation. See the [performance report](docs/GUI_PERFORMANCE_OPTIMIZATION.md).

### Phase 17 — Database Explorer and Reports (complete)

The read-only analyst catalog inspected five application tables, 13 indexes, 34 constraints and four foreign keys. All eight pinned query templates executed. The report inventory includes 33 manifest-verified files and six limited summaries. Native tests exercised cancellation, export, failed reads and refresh with isolated evidence. The full suite passed 276 tests with two host skips. See [Database Explorer](docs/DATABASE_EXPLORER.md), [Reports](docs/REPORT_CENTER.md) and [performance observations](docs/GUI_PERFORMANCE_OPTIMIZATION.md).

## Phase 18 — Retail synchronization and automatic graph updates

Implemented the [isolated retail watcher](docs/REAL_TIME_SYNCHRONIZATION.md), versioned full refresh, verified publication and automatic desktop updates. A Windows demonstration reconciled append, edit and deletion against separate PostgreSQL instances. Unchanged sources reuse verified results. Global transformations still require full recalculation. Production activation remains outside this scope.

## Phase 19 — Dynamic dataset import and adaptive profiling

Implemented [managed CSV and XLSX import](docs/DYNAMIC_DATASET_IMPORT.md), explicit schema review, generic profiling and cleaning, journalled PostgreSQL publication, adaptive charts and opt-in CSV rebuilds. A Windows demonstration switched between retail and two synthetic imports, exercised 50 switches and six watched edits and rejected schema drift. See [measurements](docs/GUI_PERFORMANCE_OPTIMIZATION.md) and [testing](docs/GUI_TESTING.md). Workbook monitoring and arbitrary SQL are outside the implementation.

Phase 19 verification completed after [approved workbook recovery](docs/WORKBOOK_RECOVERY.md). Both worksheet counts and the original hash matched. The full suite passed 356 tests with two Windows symlink skips. Production database and report fingerprints matched before and after restoration.

## Phase 20 — Settings, System Health and accessibility

Implemented local [preferences](docs/APPLICATION_SETTINGS.md), chart themes,
keyboard improvements and [diagnostics](docs/SYSTEM_HEALTH.md) across the
thirteen destinations. The full suite passed 379 tests with two environmental
symlink skips. See [native verification and limitations](docs/GUI_TESTING.md).
Screen-reader compliance and prolonged memory stability remain unverified.

## Phase 21 — Security, performance and release QA

[QA findings and decision](docs/RELEASE_READINESS.md) · **BLOCKED for public release**. The expanded Windows suite passed 424 tests with two environment skips. The isolated workbook-to-report benchmark met the 30-minute objective. Image findings remain open. See [timings](docs/PERFORMANCE_BENCHMARKS.md) and [memory study](docs/MEMORY_STABILITY.md). The 60-minute stability trial and post-edit million-row refresh remain incomplete.

## Phase 22 — Local Windows x64 packaging

The [one-directory build](docs/WINDOWS_BUILD.md) includes the native desktop application and a console companion. Only local development and executable verification were approved. The ICU, libxml2 and ACL security decisions remain open for public release.

## Remaining roadmap

Each phase requires separate approval. See the [documentation index](docs/README.md) for current guidance.

| Phase | Scope and acceptance |
| --- | --- |
| 23 | [Repository preparation](docs/PUBLICATION_CHECKLIST.md). Initial private push completed. Phase 23.1 hosted tests passed with a blocking Pillow audit finding. |
| 24 | Portfolio and documentation review. Source observed publicly accessible. Production and binary distribution remain blocked. |

## Prerequisites observed during initialization

- Python 3.14.4 and Git 2.54.0 are available.
- Python 3.11 is not installed; the project requires Python 3.11 or newer. The available Python 3.14 environment passed the dependency and package checks in Phase 0.5.
- Docker Desktop was installed after Phase 3.5. Its CLI is in the per-user installation directory rather than this PowerShell session's `PATH`; the setup command discovers it automatically.

## Development environment decision

- The Windows Python launcher lists Python 3.14.4 only; Python 3.12 is not installed.
- The selected direct dependencies have Python 3.14 compatible releases and Windows wheels. The repository pins those releases in `requirements.txt` and `requirements-dev.txt`. The isolated `.venv` passed import, dependency, test, lint, and Jupyter kernel checks.
- Docker Desktop 29.10.2 and Compose v5.8.1 are now available with a Linux engine. Each subsequent phase requires separate approval.
