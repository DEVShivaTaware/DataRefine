# DataRefine portfolio summary

## Project

DataRefine is a Python and PostgreSQL ETL and analytics project built around UCI Online Retail II, a real workbook with 1,067,371 transaction lines. The technical problem is preserving financial and row integrity while handling missing identifiers and descriptions, repeated records, unusual monetary values, and ambiguous cancellation signals. A streaming cleaner, independent audit, transactional loader, restricted SQL analyst, and eleven-stage orchestrator connect the workflow from source workbook to charts and a one-page executive report.

## Engineering decisions

- **Conservative cleaning:** Under the default `flag` policy, all 1,067,371 lines remain. 34,335 exact repeats and numerical outliers are flagged rather than deleted. The alternate removal sensitivity is calculated separately.
- **Exact money:** Python `Decimal` and PostgreSQL `NUMERIC(18,3)` preserve signed amounts. Independent audit and database checks found a financial reconciliation difference of £0.000.
- **Privacy and access:** Nonblank customer IDs become deterministic HMAC pseudonyms; missing IDs remain null. The source ID is absent from processed and rejected schemas and application tables. A restricted writer loads data, while an analyst executes approved read-only SQL. Pseudonymization is not anonymization.
- **Reproducibility:** Checksums, stage fingerprints, migrations, transactions, and locks allow validated reuse. A separate cold run started without outputs or loaded rows and completed all eleven stages in 860.751 seconds, including workbook conversion and PostgreSQL setup. A warm run took 25.653 seconds. Dataset, image, and dependency downloads were excluded from the cold measurement.

## Measured results and business interpretation

The cleaner logged 14 operations, recovered 3,140 of 4,382 blank descriptions (71.66%), and kept 243,007 missing customer IDs null. Eight SQL queries computed gross candidate sales of £20,047,619.440, cancellation value of £1,527,041.430, net candidate sales of £18,520,578.010, and a full signed amount of £19,287,250.568 in GBP. The United Kingdom contributed 85.69% of gross candidate sales; 1,035 of 4,873 qualifying products reached 80% of gross candidate sales. The top 59 ranked identifiable customers contributed 32.02% of identifiable-customer gross, and 1,312 of 5,852 identifiable purchasers were in the descriptive at-risk RFM segment. These are candidate operational metrics, not audited revenue or causal findings.

Phase 21 recorded 424 passes, zero failures and two Windows symlink skips. Coverage including instrumented Python children reached 85.68% for statements and 71.56% for branches. See [release limitations](RELEASE_READINESS.md). Both [hosted test jobs](TESTING.md) passed. The Pillow audit failed.

## Resume bullets

- Built an eleven-stage Python and PostgreSQL ETL pipeline for 1,067,371 retail transaction lines, retaining all records under a documented flag policy and reconciling signed amounts exactly.
- Implemented eight SQL analyses with joins, CTEs, window functions, and RFM segmentation; generated three business charts and a one-page executive report from verified aggregates.
- Verified 424 passing automated tests, restricted database roles, HMAC customer pseudonymization, and an isolated cold-start reproduction completed in 860.751 seconds under documented conditions.

## Interview explanation

**Why this dataset?** It is a real public transaction workbook with enough scale and quality issues to exercise acquisition, auditing, SQL, and reporting. **Why flag repeats?** The source has no unique transaction-line key, so an exact repeated row can still represent a legitimate purchase. **Why exact arithmetic?** Small floating-point differences accumulate across more than one million signed lines. **Why PostgreSQL?** It supports relational constraints, restricted roles, transactions, `NUMERIC`, and expressive analytical SQL. **Why HMAC?** Deterministic keys allow customer-level analysis without publishing original identifiers, while acknowledging that pseudonyms remain linkable. **How is loading idempotent?** Source and processed checksums, audit identity, migration history, transaction locks, and reconciliation let the loader verify and reuse an identical completed run; incompatible replacement is blocked. **How are metrics defined?** Sale and cancellation candidates use explicit classifications and denominators documented in [BUSINESS_METRICS.md](BUSINESS_METRICS.md). **What remains limited?** Settlement status is unspecified, cancellations are unmatched, some customer IDs are missing, first/last months are partial, image security findings remain open, real Windows symlink checks were skipped, and the hosted dependency audit remains blocked.
