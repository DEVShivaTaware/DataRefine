# DataRefine

![Python 3.14](https://img.shields.io/badge/Python-3.14-blue) ![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-blue) [![MIT license](https://img.shields.io/badge/License-MIT-green)](LICENSE)

DataRefine combines a Windows desktop application and an eleven-stage Python CLI. Follow a retail transaction from workbook validation through cleaning and PostgreSQL loading to eight SQL analyses and an executive report.

The default policy retained **1,067,371 transaction lines**, flagged 34,335 exact repeats and logged 14 cleaning operations. The signed total reconciled to **£19,287,250.568** with a **£0.000** difference.

![Desktop Overview with retail indicators and interactive charts](docs/screenshots/overview.png)

*Windows application captured during Phase 21. The screenshots show aggregate retail reports.*

**Local development only.** Start with the [offline desktop](#install-and-run) or [build the Windows executable](#windows-executable). The [release assessment](docs/RELEASE_READINESS.md) lists open security issues.

## Import your own table

Launch `.\.venv\Scripts\python.exe -m datarefine gui` and choose **Import dataset**. Preview a CSV or select one visible XLSX worksheet. Confirm column types, privacy and cleaning rules before processing. The generic desktop profile uses a separate PostgreSQL service per dataset. It supports verified reports, configurable charts and opt-in CSV monitoring. The original CLI and Online Retail II dashboards remain specialized.

Read [import requirements](docs/DYNAMIC_DATASET_IMPORT.md), [statistics](docs/ADAPTIVE_PROFILING.md), [cleaning](docs/GENERIC_CLEANING_ENGINE.md), [the library](docs/DATASET_LIBRARY.md), [storage](docs/GENERIC_DATABASE_STORAGE.md) and [charts](docs/ADAPTIVE_VISUALIZATION.md). The following portfolio figures refer to the retail dataset.

## Contents

- [Problem and approach](#problem-and-approach)
- [Architecture](#architecture)
- [Dataset and attribution](#dataset-and-attribution)
- [Data quality](#data-quality)
- [PostgreSQL model](#postgresql-model)
- [SQL analysis and findings](#sql-analysis-and-findings)
- [Visualizations and executive report](#visualizations-and-executive-report)
- [Install and run](#install-and-run)
- [Desktop preview](#desktop-preview)
- [Windows executable](#windows-executable)
- [Project structure](#project-structure)
- [Testing, security, and performance](#testing-security-and-performance)
- [Limitations, licensing, and author](#limitations-licensing-and-author)

## Problem and approach

The original transactions include **243,007** missing customer identifiers, **4,382** blank descriptions, **34,335** exact repeated rows after their first occurrence, inconsistent text whitespace, negative quantities, zero and negative prices, extreme numerical values, and events that cannot be classified as confirmed purchases or returns. Removing such rows indiscriminately would change monetary totals and could discard legitimate events.

DataRefine preserves the workbook, validates its CSV conversion, profiles quality, and applies a documented cleaning policy. The default policy flags duplicates and outliers while retaining valid rows. An independent audit checks lineage, output checksums, classifications, and exact `Decimal` totals before PostgreSQL loading. A restricted writer loads data transactionally; an analyst role executes eight approved SQL queries. Charts and a one-page executive report use the verified aggregates.

## Architecture

```mermaid
flowchart LR
    X[Source Excel workbook] --> C[CSV conversion]
    C --> V[Raw validation]
    V --> P[Data profiling]
    P --> K[Cleaning engine]
    K --> A[Independent audit]
    A --> D[PostgreSQL loading]
    D --> Q[SQL analytics]
    Q --> Z[Visualization]
    Z --> E[Executive reporting]
    O[CLI and 11-stage orchestrator] -. runs and checks .-> C
    O -. runs and checks .-> D
    O -. runs and checks .-> E
    F[Environment configuration] -. supplies settings .-> O
    O -. records status .-> L[Local logs and stage state]
    G[Qt Quick desktop] -->|execution controls| O
    G -->|validated aggregates| R[Local reports and ECharts]
    G -->|read-only analyst| D
    G -->|generic imports| I[Separate dataset storage and profiling]
```

Each stage checks the identity and status of the artifacts it consumes. The orchestrator reuses unchanged validated outputs, blocks incompatible data replacement, and records failures without publishing a successful run. See [pipeline documentation](docs/PIPELINE_AUTOMATION.md).

**Stack:** Python 3.14.4 in the verified environment (package requirement: Python 3.11+), Pandas, NumPy, openpyxl, PostgreSQL 17.12, SQLAlchemy, psycopg2, Docker and Docker Compose, Matplotlib, Seaborn, JupyterLab, pytest, pytest-cov, Ruff, pip-audit, Git, and a prepared GitHub Actions workflow. Remote Actions execution has not yet been verified.

## Dataset and attribution

The source is **Online Retail II**, published by the UCI Machine Learning Repository. Cite it as: **Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D.** The [official dataset page](https://archive.ics.uci.edu/dataset/502/online+retail+ii) lists the [CC BY 4.0 license](https://creativecommons.org/licenses/by/4.0/). This repository does **not** redistribute the raw workbook, converted CSV, processed CSV, or rejected rows.

The workbook has two sheets: `Year 2009-2010` (**525,461** records) and `Year 2010-2011` (**541,910**), covering observations from **1 December 2009 through 9 December 2011**. The actual headers are `Invoice`, `StockCode`, `Description`, `Quantity`, `InvoiceDate`, `Price`, `Customer ID`, and `Country`. They differ slightly from UCI's descriptive variable names. [UCI’s variable dictionary](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii) specifies sterling for the workbook’s `Price` field. The source has no line-level unique ID, verified tax or fulfillment state, or matched return reference. UCI does not publish a reference checksum for this workbook, so the local SHA-256 proves preservation within this project, not independent byte-for-byte provenance. See the [data dictionary](docs/DATA_DICTIONARY.md) and [dataset metadata](reports/quality/dataset_metadata.json).

## Data quality

| Measure | Raw observation | Audited output under `flag` policy |
| --- | ---: | ---: |
| Records | 1,067,371 | 1,067,371 retained; none removed or quarantined |
| Blank descriptions | 4,382 | 3,140 conservatively recovered; 1,242 remain blank |
| Missing customer IDs | 243,007 | Remain null; nonblank IDs become HMAC pseudonyms |
| Exact repeated rows after first | 34,335 | Retained and flagged |
| Quantity outlier flags | 116,489 | Retained and flagged |
| Price outlier flags | 68,105 | Retained and flagged |
| Signed amount difference | — | **£0.000** after independent reconciliation |

Description recovery was **71.66%** of original blanks. Flags can overlap, and retaining every record does not mean every value is error-free. The signed total across all classifications is **£19,287,250.568**, not audited revenue. The [cleaning policy](docs/CLEANING_POLICY.md), [processed dictionary](docs/PROCESSED_DATA_DICTIONARY.md), and [audit report](reports/quality/data_quality_report.md) explain the rules and remaining uncertainty.

## PostgreSQL model

```mermaid
erDiagram
    customers o|--o{ invoices : identifies
    invoices ||--o{ transaction_items : contains
    products ||--o{ transaction_items : describes
    pipeline_runs ||--o{ transaction_items : loads

    customers {
        text customer_key PK
    }
    products {
        text stock_code PK
        text reference_description
    }
    invoices {
        text invoice_number PK
        text customer_key FK
        text country
    }
    pipeline_runs {
        text run_id PK
        text source_checksum
        text processed_checksum
    }
    transaction_items {
        text transaction_line_id PK
        bigint source_row_number
        text invoice_number FK
        text stock_code FK
        text pipeline_run_id FK
        numeric unit_price
        numeric line_amount
    }
```

`transaction_items` has one row per retained source line, including exact repeats. `invoices.customer_key` is nullable when the source customer ID is missing. Monetary columns use `NUMERIC(18,3)`; the original source ID is never stored. Five checksum-verified migrations define the schema, constraints, indexes, and restricted roles. The audited load contains **5,942 customers, 5,304 products, 53,628 invoices, and 1,067,371 transaction lines**. See [database architecture](docs/DATABASE_ARCHITECTURE.md) and [loading design](docs/DATABASE_LOADING.md).

## SQL analysis and findings

The eight [approved SQL queries](sql/analysis) cover monthly sales performance, country performance, product performance, customer contribution, monthly growth, product cancellation candidates, RFM customer segmentation, and product sales concentration. They use joins, CTEs, conditional aggregation, window functions, ranking, `LAG`, and cumulative contribution. Exact populations and denominators are in [business metric definitions](docs/BUSINESS_METRICS.md).

Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue.

| Candidate measure | Observed value (GBP) |
| --- | ---: |
| Gross candidate sales | £20,047,619.440 |
| Cancellation value | £1,527,041.430 |
| Net candidate sales | £18,520,578.010 |
| Full signed transaction amount | £19,287,250.568 |
| Average order value across 39,513 qualifying purchase invoices | £507.368 |

The United Kingdom contributed **85.69%** of gross candidate sales. **1,035 of 4,873** qualifying products reached **80%** of gross candidate sales. The top **59** ranked identifiable customers contributed **32.02%** of identifiable-customer gross. RFM placed **1,312 of 5,852** identifiable purchasers in a descriptive at-risk segment; it is not a prediction. Stock code `23843` had **£168,469.600** gross candidate sales and **£0.000** net candidate sales because cancellation candidates offset the gross amount. Excluding the **34,335** flagged exact repeats would lower net candidate sales by **£400,724.360**; repeats may be legitimate. These are exploratory candidate measures, **not audited accounting revenue**. Read the [SQL findings](reports/analysis/sql_findings.md) for context.

## Visualizations and executive report

### Monthly sales performance

![Monthly sales performance](reports/charts/monthly_sales_performance.png)

[SVG version](reports/charts/monthly_sales_performance.svg). November 2011 was the highest complete observed month for gross candidate sales; the first and last months are partial.

### Top 10 product performance

![Top 10 product performance](reports/charts/top_10_product_performance.png)

[SVG version](reports/charts/top_10_product_performance.svg). The chart separates gross and net candidate performance, including products with large cancellation-candidate offsets.

### Product sales concentration

![Product sales concentration](reports/charts/product_sales_concentration.png)

[SVG version](reports/charts/product_sales_concentration.svg). The first 1,035 qualifying products reached 80% of gross candidate sales; this does not establish a general 80/20 rule.

The [executive Markdown report](reports/analysis/executive_findings.md) and [one-page A4 PDF](reports/analysis/executive_findings.pdf) condense verified metrics, five findings, implications, duplicate sensitivity, and limitations for portfolio review.

## Install and run

The project was **tested on Windows with PowerShell, Python 3.14.4, Docker Desktop 29.10.2, Docker Compose v5.8.1, and PostgreSQL 17.12**. Package metadata requires Python 3.11+, but the pinned environment and full pipeline were verified on 3.14.4. Linux/macOS support has not been verified end to end; the prepared CI workflow targets a Linux runner with synthetic fixtures.

### Explore the included reports

From the repository root in PowerShell, install Python dependencies and launch the desktop. Overview can read local aggregates without provisioning PostgreSQL or downloading the workbook.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[gui]"
.\.venv\Scripts\python.exe -m datarefine gui
```

### Optional retail pipeline

Use a separate development workspace with Git and Docker Desktop running Linux containers. Review the [PostgreSQL image findings](docs/DOCKER_SECURITY_CHECKPOINT.md) before provisioning. Keep local credentials and customer keys private.

From a fresh checkout in PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts\init_customer_key.py
.\.venv\Scripts\python.exe scripts\setup_database.py
.\.venv\Scripts\python.exe scripts\acquire_dataset.py
```

`init_customer_key.py` creates a private `.env` with a new HMAC key; `setup_database.py` appends only missing database credentials and starts the local PostgreSQL service. Keep the key to reproduce customer pseudonyms. **Use `.env.example` as a reference; do not copy its placeholders over the generated `.env`.** The acquisition script reuses an approved local workbook or downloads it from [UCI](https://archive.ics.uci.edu/dataset/502/online+retail+ii), validates it, and converts both sheets. Dataset files remain Git ignored.

Run the pipeline from the project root:

```powershell
.\.venv\Scripts\python.exe -m datarefine doctor
.\.venv\Scripts\python.exe -m datarefine run --dry-run
.\.venv\Scripts\python.exe -m datarefine run --input data/raw/online_retail_ii.csv
.\.venv\Scripts\python.exe -m datarefine status
```

`doctor` checks prerequisites; `--dry-run` lists planned stage actions without changing data; `run` performs or safely reuses the eleven stages; `status` checks the last successful run and current artifacts. The explicit input must be the approved raw CSV identity. A failed identity check blocks execution instead of replacing a loaded dataset. [Pipeline documentation](docs/PIPELINE_AUTOMATION.md) covers errors, locking, and reuse.

## Desktop preview

![Data Profiling dashboard showing raw dataset quality indicators](docs/screenshots/profiling.png)

The desktop has 13 destinations, including cleaning, business analytics, pipeline monitoring, database exploration, reports and settings. See the [GUI architecture](docs/GUI_ARCHITECTURE.md).

Use the existing Windows environment from the project root. Overview can use
the aggregate reports offline. Dataset Explorer needs the matching loaded
PostgreSQL database and local analyst configuration. The CLI works without Qt.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[gui]"
.\.venv\Scripts\python.exe -m datarefine gui
```

Overview shows eight indicators, interactive monthly sales, four supporting
charts and a system summary. Hover or focus a sales card for its exact value.
Use the lightning button to reduce motion and the circular arrow to reload
reports after a CLI run. Refresh also checks PostgreSQL connectivity with the
analyst account. Valid reports remain available offline.

Open [Dataset Explorer](docs/DATASET_EXPLORER.md) to search processed lines,
combine filters, sort and inspect cleaning flags. Export page saves the current
25, 50 or 100-row page to a local CSV outside the checkout. Keep row-level
exports private.

Choose [Data Profiling](docs/DATA_PROFILING_DASHBOARD.md) for eight views of
the raw CSV. Explore missingness, duplicate definitions, histograms, IQR
screening, individual columns, time patterns and quality checks. The page
uses local aggregates and works without a database connection. The pipeline verifies or regenerates matching distributions during profiling.

Open [Data Cleaning](docs/DATA_CLEANING_DASHBOARD.md) to review historical
changes, trace 14 audited operations and reconcile signed amounts against
the database load report. The Audit section exports up to 14 filtered
aggregate steps. Refresh checks local evidence without running cleaning.
Open [Business Analytics](docs/BUSINESS_ANALYTICS_DASHBOARD.md) for
Sales, Product, Customer and Geographical Analytics. The four pages
share a verified snapshot of eight local SQL aggregates. Explore monthly
growth, the financial bridge, product concentration, cancellation ratios,
customer segments and market shares. Search and sort the tables, select
rows for details or export the current aggregate page. Refresh checks for
a newly published report set.

Open [Database Explorer](docs/DATABASE_EXPLORER.md) for live PostgreSQL
metadata, the retail relationship diagram, bounded public projections,
load reconciliation and eight read-only query templates. Open
[Reports](docs/REPORT_CENTER.md) to check local evidence, preview
aggregate results and export approved copies outside the project.
All thirteen desktop destinations are available. Refreshing retail reports
does not start processing. Use [Settings](docs/APPLICATION_SETTINGS.md)
for local preferences and [System Health](docs/SYSTEM_HEALTH.md) for
read-only diagnostics. F1 opens help. See the [user guide](docs/USER_GUIDE.md)
and [keyboard shortcuts](docs/ACCESSIBILITY.md).

The desktop [retail synchronization guide](docs/REAL_TIME_SYNCHRONIZATION.md)
explains how to monitor a separate CSV and refresh dashboards automatically.
Monitoring starts disabled. A changed file rebuilds an isolated PostgreSQL
dataset and reports before the app switches views. Production stays separate.
See [versioning](docs/DATASET_VERSIONING.md) and [recovery](docs/SYNCHRONIZATION_RECOVERY.md).

Open [Pipeline Monitor](docs/PIPELINE_MONITOR.md) for readiness checks,
a dry run, the eleven-stage timeline, filtered logs and previous results.
Run Pipeline requires confirmation. Cancellation waits for a safe stage
boundary. A successful verified GUI run refreshes the dashboards.

The [desktop stability guide](docs/GUI_PERFORMANCE_OPTIMIZATION.md)
covers the native memory benchmark, chart reuse and readiness checks.

See [desktop architecture and notices](docs/GUI_ARCHITECTURE.md),
[design system](docs/GUI_DESIGN_SYSTEM.md) and [GUI verification](docs/GUI_TESTING.md).

## Windows executable

Build locally on Windows x64 from the checkout with the virtual environment above.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[gui,packaging]" psutil==7.2.2
.\scripts\build_windows.ps1 -UseCheckout
.\dist\DataRefine\DataRefine.exe
.\dist\DataRefine\DataRefineCLI.exe status
```

Keep the entire PyInstaller directory together. The measured build occupied 681.41 MiB. Git excludes the binaries. Reports, data and database services remain external. See [Windows build instructions](docs/WINDOWS_BUILD.md) for runtime requirements and workspace association.

## Project structure

```text
DataRefine/
├── .github/             # prepared CI and dependency update configuration
├── docs/                # data, architecture, security, testing, portfolio guides
├── notebooks/           # three executed aggregate notebooks
├── reports/             # public aggregate quality, analysis, chart, pipeline reports
├── scripts/             # stage entry points and isolated benchmark
├── sql/                 # five migrations and eight analytical queries
├── src/datarefine/      # acquisition, validation, cleaning, audit, DB, analysis, orchestration
├── tests/               # synthetic and isolated PostgreSQL tests
├── compose.yaml
├── pyproject.toml
├── requirements.txt
└── requirements-dev.txt
```

Raw, processed, and rejected datasets, `.env`, logs, virtual environments, caches, local coverage files, and database storage are excluded from the public repository.

## Testing, security, and performance

| Local evidence | Result |
| --- | --- |
| Phase 21 automated suite | 424 passed, zero failed, two Windows symlink skips. Coverage including instrumented Python children reached 85.68% of statements and 71.56% of branches. |
| [Isolated performance measurements](docs/PERFORMANCE_BENCHMARKS.md) | Cold 860.751 s including conversion and PostgreSQL setup, warm 25.653 s. The workbook, image and installed dependencies were available locally. |
| [Phase 22 packaging](docs/WINDOWS_BUILD.md) | Five targeted tests passed. Local verification covered 13 destinations, seven chart callbacks, preferences, database connectivity and shutdown. |

[Testing instructions](docs/TESTING.md) cover local checks and CI. Hosted Actions remain unverified. These measurements describe earlier builds.

## Limitations, licensing, and author

- **Security.** The existing PostgreSQL image scan matched six critical and 61 high findings. Applicability varies. ICU, libxml2 and ACL issues remain open in the [remediation assessment](docs/DOCKER_SECURITY_CHECKPOINT.md). Public release is blocked.
- **Stability.** The [desktop study](docs/MEMORY_STABILITY.md) recorded 41 min 19 s of steady operation and 1,378 navigations. Some memory measures grew. The full hour, shutdown after that workload and GPU context recovery remain unverified.
- **Synchronization.** The isolated million-row watch published the initial snapshot and detected an append. The run stopped before the revised snapshot was published. End-to-end refresh at that size remains unverified.
- **Interpretation.** Settlement and fulfillment are unknown. Cancellations remain unmatched and missing customer IDs limit customer analysis. Pseudonyms remain linkable.

DataRefine code and documentation use the [MIT License](LICENSE), copyright © 2026 Shivam Balasaheb Taware. [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii), Chen (2012), remains separately licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Third-party libraries retain their own licenses. No dataset files are redistributed here.

Bundled Apache ECharts retains its [license](src/datarefine/gui/resources/charts/LICENSE) and [notice](src/datarefine/gui/resources/charts/NOTICE). Review [Windows notices](windows/NOTICE.txt) and native dependency terms before redistribution.
