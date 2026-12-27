# DataRefine — Retail ETL & SQL Analytics

**Stack** — Python, Pandas, PostgreSQL, SQL, Docker Compose, PySide6, pytest, GitHub Actions

[GitHub repository](https://github.com/DEVShivaTaware/DataRefine) · [Analytical evidence](../reports/analysis/sql_findings.md) · [Quality audit](../reports/quality/data_quality_report.md)

A reproducible retail data pipeline and desktop application for investigating data quality, purchase patterns and customer segments in UCI Online Retail II.

## Three CV bullets

- Processed 1,067,371 retail transaction lines through an 11-stage Python and PostgreSQL ETL pipeline, retaining all rows and flagging 34,335 exact repeats.
- Recovered 3,140 of 4,382 missing product descriptions using consistent stock-code mappings and reconciled signed line amounts to a £0.000 difference.
- Used eight SQL analyses to measure product concentration and segment 5,852 identifiable purchasers by recency, frequency and monetary value (RFM).

## Interview context

Use verbs that reflect your contribution and be ready to explain the role of AI coding assistance. These are observed results on historical data. RFM is rule-based. No business uplift or predictive performance was measured.

[Testing evidence](TESTING.md) separates 431 collected cases from the earlier hosted jobs with 341 and 361 passes respectively. They overlap. The dependency audit failed. Omit test counts from the CV bullets.
