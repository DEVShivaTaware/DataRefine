# DataRefine — Retail ETL & SQL Analytics

Missing customer IDs, repeated lines and unmatched cancellations make retail totals hard to interpret.<br>
DataRefine uses Python to validate and clean the records, then PostgreSQL to analyse purchasing patterns.<br>
It retained **1,067,371 transaction lines**, recovered **3,140 descriptions** and reconciled signed amounts to **£0.000 difference**.

[![CI on main](https://github.com/DEVShivaTaware/DataRefine/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/DEVShivaTaware/DataRefine/actions/workflows/ci.yml) · [Documentation](docs/README.md) · [One-page findings](reports/analysis/executive_findings.pdf)

## Key analytical findings

- The [United Kingdom](reports/analysis/country_performance.csv) accounted for **85.69%** of £20,047,619.440 in gross candidate sales. Subtracting £1,527,041.430 in cancellation value gives £18,520,578.010 net candidate sales.
- The first [1,035 of 4,873 products](reports/analysis/product_sales_concentration.csv) ranked by gross reached 80% of the total.
- The [top 59 purchasers](reports/analysis/customer_contribution_summary.csv) accounted for 32.02% of gross **among identifiable purchasers**. [RFM](reports/analysis/customer_rfm_segments.csv) classified 1,312 of 5,852 as at risk based on purchase history. This label does not predict churn.

## Dataset overview

[UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) spans 1 December 2009 to 9 December 2011. Each row represents one invoice line. The [eight source columns](docs/DATA_DICTIONARY.md) include quantity, unit price, invoice date and country. Only aggregate results are included here.

## Data cleaning methodology

The default `flag` policy retained **100% of rows**. It marked 34,335 exact repeats after the first occurrence because identical lines can represent separate purchases. Removing them would reduce the signed amount by £431,716.870.

The cleaner filled 3,140 of 4,382 blank descriptions only where an eligible stock code had one consistent normalized description. It kept 243,007 missing customer IDs null and pseudonymized known IDs. The [independent audit](reports/quality/data_quality_report.md) reconciled **£19,287,250.568** across all classifications, including lines outside the sales measures.

## ETL pipeline architecture

```mermaid
flowchart LR
    A[Workbook] --> B[Validated CSV] --> C[Profile and clean]
    C --> D[Independent audit] --> E[PostgreSQL]
    E --> F[SQL aggregates] --> G[Charts and reports]
```

The [11-stage CLI](docs/PIPELINE_AUTOMATION.md) checks inputs, records artifact hashes and blocks downstream work after a failure. The desktop reads validated reports and uses restricted database access for exploration.

## PostgreSQL and SQL analytics

[Five related tables](docs/DATABASE_ARCHITECTURE.md) preserve line-level detail and loading history. [Eight SQL queries](sql/analysis) cover monthly performance and growth, countries, products, cancellation ratios, sales concentration, customer contribution and recency, frequency and monetary value (RFM).

[Metric definitions](docs/BUSINESS_METRICS.md) explain why unmatched cancellations cannot establish return rates and why growth excludes comparisons involving partial months.

## Visualizations

![Monthly gross and net candidate sales with cancellation values](reports/charts/monthly_sales_performance.png)

[Top products](reports/charts/top_10_product_performance.png) · [Sales concentration](reports/charts/product_sales_concentration.png) · [SQL findings](reports/analysis/sql_findings.md)

## Installation and quick start

For local study on Windows x64 with Python 3.14, run these commands in PowerShell. This project is independent of the similarly named DataRefine package on PyPI. Install from the checkout.

```powershell
git clone https://github.com/DEVShivaTaware/DataRefine.git
Set-Location DataRefine
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[gui]"
.\.venv\Scripts\python.exe -m datarefine --help
.\.venv\Scripts\python.exe -m datarefine gui
```

Overview can display the bundled reports offline. For a separate development database, review the [security gates](docs/RELEASE_READINESS.md) and [setup instructions](docs/README.md#local-retail-setup) first.

## Testing and CI

The [latest reviewed run](https://github.com/DEVShivaTaware/DataRefine/actions/runs/52137872125) passed Python quality and PostgreSQL integration. **CI failed** on the Pillow dependency audit. [Testing notes](docs/TESTING.md) distinguish historical outcomes from 431 locally collected cases.

## Desktop application

Explore data quality, inspect transaction flags and compare business metrics in the [Qt desktop application](docs/USER_GUIDE.md). Dataset Explorer requires a matching database and analyst credentials.

![Windows Overview dashboard](docs/screenshots/overview.png)
![Raw data profiling dashboard](docs/screenshots/profiling.png)

## Windows executable

[Build locally with PyInstaller](docs/WINDOWS_BUILD.md). Keep the complete output directory together. No executable or database image is distributed here.

## Security and known limitations

Source is public for portfolio and technical review. Local educational use is supported. **Production deployment and public binary or image distribution remain blocked.** Source availability carries no security clearance.

[Open issues](docs/RELEASE_READINESS.md) include Pillow, ICU, libxml2 and ACL, an incomplete hour-long stability trial and unverified publication of a million-row refresh after an edit. Pseudonyms remain linkable.

## Dataset attribution and licensing

Chen, D. (2012). [Online Retail II](https://doi.org/10.24432/C5CG6D). UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Derived reports reflect the [cleaning policy](docs/CLEANING_POLICY.md).

Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue.

Project code and documentation © 2026 Shivam Balasaheb Taware, [MIT](LICENSE). See the Apache ECharts [license](src/datarefine/gui/resources/charts/LICENSE) and [notice](src/datarefine/gui/resources/charts/NOTICE) and [Windows notices](windows/NOTICE.txt).
