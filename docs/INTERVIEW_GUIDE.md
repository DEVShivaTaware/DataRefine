# DataRefine interview guide

Start with a decision, explain the evidence, then name the assumption that could change your answer. Try each exercise before reading the sample answer. Use only the included aggregates or invented examples.

## What problem does the project solve?

A retailer wants to compare purchasing patterns without losing records when an invoice repeats or a customer is unknown. [Source columns](DATA_DICTIONARY.md) describe invoice lines. One purchase can occupy several rows.

**Why does the unit of analysis matter?** Three products on one invoice give three lines but only one order. Counting rows overstates order frequency. I would use distinct qualifying invoices for orders and sum signed line amounts for the all-line reconciliation.

**Try it.** Sketch two invoices with two items each. Calculate line count, invoice count and units separately.

## How does a workbook become a report?

A stage consumes an input and produces an output or a validation result. Follow [pipeline.py](../src/datarefine/pipeline.py) and [pipeline_state.py](../src/datarefine/pipeline_state.py) alongside the [stage contract](PIPELINE_AUTOMATION.md).

| Stage | Input and result |
| --- | --- |
| 1. Environment | Check configuration and prerequisites before processing. |
| 2. Acquisition | Preserve the workbook and combine its two sheets into a CSV with metadata. |
| 3. Raw validation | Check file boundaries and headers before trusting the CSV. |
| 4. Profiling | Measure missingness, repeated rows and distributions. |
| 5. Cleaning | Apply policy to lines and write processed rows, flags and operation counts. |
| 6. Independent audit | Compare raw, processed and rejected populations and signed totals. |
| 7. PostgreSQL setup | Verify infrastructure, roles and migrations. |
| 8. Transactional load | Stage audited records and populate related tables in a transaction. |
| 9. SQL analysis | Produce eight aggregate result tables with restricted analyst access. |
| 10. Visualization and reporting | Turn validated aggregates into charts and executive findings. |
| 11. Final verification | Check artifact identities and record completion status. |

**Why store hashes?** A successful filename alone cannot prove that a report belongs to the current input. A changed hash invalidates reuse. A checksum alone cannot authenticate an untrusted producer.

**Try it.** Explain why a failed audit should block loading even if PostgreSQL is healthy.

## Python and Pandas

A DataFrame is a table and a Series is one column. [profiling.py](../src/datarefine/profiling.py) reads CSV chunks, builds masks for present values and parses numbers and dates. A mask selects rows satisfying a condition. Parsing with coercion allows a profile to count malformed inputs separately from original blanks.

**Why chunk the CSV?** Chunks limit memory, but chunk medians cannot simply be averaged. Counts can be added. Global distinct counts and duplicate detection need cross-chunk state. Inspect [cleaning](../src/datarefine/cleaning) for the separate policy implementation.

**Try it.** Split [1, 2, 100] into [1, 2] and [100]. Compare the mean of chunk means with the true mean and propose a weighted calculation.

## Three cleaning decisions

Consult the [policy](CLEANING_POLICY.md) and [independent audit](../reports/quality/data_quality_report.md).

| Interview question | Sample answer | Exercise |
| --- | --- | --- |
| Why keep exact repeats? | All original fields match, but there is no unique source line key. We flag occurrences after the first. Removing 34,335 repeats would lower the signed total by £431,716.870. | Compare two identical rows with two lines sharing only invoice and stock code. |
| Why fill descriptions but leave customer IDs missing? | Eligible product codes with consistent usable normalized text support recovery. Guessing a customer creates false relationships. Only 3,140 of 4,382 blanks met the description rule. Missing IDs still contribute to country totals. | Decide what to do when one code has two plausible descriptions. |
| Is a large order an error? | IQR measures the middle half of values. Flag observations strictly below Q1 − 1.5 × IQR or above Q3 + 1.5 × IQR. Bulk orders and cancellations deserve review before removal. | With Q1 = 1 and Q3 = 10 the fences are −12.5 and 23.5. Classify 23, 24 and −13. |

## Money and reconciliation

[Audit code](../src/datarefine/audit.py) and the [database loader](DATABASE_LOADING.md) check both population and financial integrity. Python Decimal and PostgreSQL NUMERIC preserve decimal units. Line amount is quantity × unit price. Retaining all lines yielded £19,287,250.568 on both sides.

**Why is net candidate sales different?** Gross sums positive sale candidates. Cancellation value is the magnitude of negative cancellation candidates. Subtracting gives £18,520,578.010. The signed audit includes every classification. Matching totals alone can hide offsetting errors, so check row identities and counts too.

**Try it.** Multiply 3 by 0.125 using Decimal from strings. Explain why rounding each unit to pennies first changes the result.

## PostgreSQL and Docker

A primary key identifies a row. A foreign key checks a relationship. [Migrations](../sql/migrations) define [five application tables](DATABASE_ARCHITECTURE.md). A transaction line has a unique `transaction_line_id` and references an invoice, product and pipeline run. The invoice can reference a customer or retain a null key. A date index helps selective time filters at the cost of extra storage and write work.

**Why avoid one wide table?** Separate invoice and product relationships reduce repeated metadata and enforce references. They add joins, so compare plans before adding indexes. Grouping by invoice and stock code alone could lose legitimate lines.

**How is provisioning isolated?** [Compose](../compose.yaml) publishes PostgreSQL on loopback and persists the cluster in a named volume. [Setup](../scripts/setup_database.py) provisions roles and migrations. The loader writes inside a transaction and the analyst reads. Staging and rollback prevent partially committed loads. A persistent volume is not a backup.

**Try it.** Trace the path from transaction to customer. Explain why an inner join to customers would drop anonymous purchases.

## Eight SQL questions

A common table expression (CTE) names an intermediate result. A window function computes across rows while keeping each result row. For example, `LAG` retrieves the preceding month. `GROUP BY` instead collapses rows into groups. Compare the [metric contracts](BUSINESS_METRICS.md) with [saved outputs](../reports/analysis).

| Query and interview question | Sample answer tied to this implementation | Practical check |
| --- | --- | --- |
| [1. Monthly performance](../sql/analysis/01_monthly_sales_performance.sql) How do you avoid counting every line as an order? | Conditional sums separate gross, cancellation and signed amounts. Average order value uses gross per distinct qualifying invoice. | Trace a two-line invoice through the denominator. |
| [2. Countries](../sql/analysis/02_country_performance.sql) What is the UK share? | Divide UK gross £17,179,301.330 by all-country gross £20,047,619.440. The [CSV](../reports/analysis/country_performance.csv) reports 85.6924752657814817%. | Explain why anonymous lines stay in this calculation. |
| [3. Products](../sql/analysis/03_product_performance.sql) Why use dense rank? | Products with equal gross share rank and the next rank has no gap. Sales rank says nothing about profit. | Rank 10, 10 and 8. |
| [4. Customer contribution](../sql/analysis/04_customer_contribution.sql) Who is included? | The top 1% band rounds up to 59 of 5,852 identifiable buyers. Their 32.02% share uses £17,376,362.560 identifiable gross. Only bands are reported. | Recompute the share using all customers and explain the change. |
| [5. Growth](../sql/analysis/05_monthly_growth.sql) Why is January 2010 growth blank? | The preceding December is flagged partial. Compare adjacent complete months with positive bases. February gross fell about 11.65% from January. | Verify using [growth output](../reports/analysis/monthly_growth.csv). |
| [6. Cancellations](../sql/analysis/06_product_cancellation_analysis.sql) Can a ratio exceed 100%? | Yes. At or above the qualifying sold-unit minimum, cancellation units are compared with sold units without matching original orders. | Compute 248 divided by 243 as a percentage. |
| [7. RFM](../sql/analysis/07_customer_rfm_segmentation.sql) How are buyers compared? | Score days since last purchase, distinct invoices and gross spend among identifiable buyers. The rule below describes past behaviour. | Explain why anonymous customers cannot receive reliable scores. |
| [8. Concentration](../sql/analysis/08_product_sales_concentration.sql) How many products reach 80%? | A cumulative gross sum ordered by gross descending then code crosses 80% at rank 1,035 of 4,873 qualifying products. | Explain why a tie breaker matters at the threshold. |

### How does RFM scoring work?

Use 10 December 2011, one day after the last observed line, as the reference. A purchase on 9 December has recency one day. `CUME_DIST` gives the fraction of the population at or below each value. Multiply by five and round upward. Reverse the recency score because fewer days is better. Ties share a score, so group sizes can differ.

**What makes someone at risk?** The ordered SQL rules assign that label when recency score ≤ 2 and either frequency or monetary score ≥ 3. There are 1,312 such buyers, compared with 1,328 Champions scoring at least four on every measure. There is no observed churn outcome here.

**Try it.** Classify scores (2, 4, 1) and (5, 5, 5). Discuss how a new reference date or different buyer population could affect interpretation.

## Testing and security

**Can a passing test job establish release readiness?** No. [GitHub Actions](../.github/workflows/ci.yml) separates Python quality, PostgreSQL integration and dependency scanning. The [hosted results](TESTING.md) show both test jobs passed while OSV flagged Pillow. A symlink test that Windows could not exercise ran on Linux. Collection alone never checks assertions.

**What remains risky?** HMAC keys protect original identifiers but repeated pseudonyms remain linkable. Parameterized values and approved SQL templates constrain access. [Release gates](RELEASE_READINESS.md) still cover Pillow, ICU, libxml2, ACL, prolonged stability and edited synchronization.

**Try it.** Explain why replacing a failed audit with a passing badge would hide evidence. Then identify one assertion in [the acquisition tests](../tests/test_acquisition.py) that proves path rejection.
