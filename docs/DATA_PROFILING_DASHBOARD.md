# Raw data profiling dashboard

Open DataRefine and choose **Data Profiling**. The page describes the raw UCI Online Retail II CSV. The processed Dataset Explorer and the monetary Overview have different populations and measures. Use the circular arrow to check local reports again. Use the lightning control to reduce motion. Scroll for detailed statistics and the report inventory.

## Using the eight sections

| Section | What to inspect |
| --- | --- |
| Overview | Eight counts, profile timestamp in UTC, raw date coverage and country shares by transaction lines. Switch to Signals for overlapping anomalies. |
| Missing values | Compare blank counts, hover over the stacked bars for present counts, and inspect the two-field joint matrix. |
| Duplicates | Compare repeats after the first with the first or unique rows. Switch to Key recurrence for repeated invoice and stock-code groups. |
| Distributions | Choose Quantity or Price and a scale. Drag the range slider. Reset zoom restores the selected scale. The title reports the active interval and the numbers shown and excluded. |
| Outliers | Inspect observed inlier whiskers, theoretical fences and separate tail counts. Rates uses the full valid population. |
| Columns | Select any source field. The detail panel reports CSV representation, logical type, validation and risks. Scroll for available frequencies or numerical details. |
| Time | Compare monthly line counts with hourly activity. Timestamp values retain source time with no inferred timezone. |
| Quality | Review the numerator, denominator, share and meaning of each signal. Scroll for the artifact inventory. |

## Inputs and reproducibility

The dashboard reads fixed files under reports. It does not load the raw CSV, run the pipeline or query the database.

| File | Authority |
| --- | --- |
| pipeline/pipeline_run_summary.json | Completed run, raw identity, row count and existing artifact SHA-256 values |
| quality/dataset_metadata.json | Dataset name, conversion status, original schema, generated CSV identity and population |
| quality/quality_profile.json | Column statistics, joint blank totals, exact repeats, cancellation overlap, text diagnostics, observed whiskers, signed histograms, temporal counts and country ranking |
| quality/quality_profile.md | Hash-checked companion for human inspection. No Markdown or HTML is executed. |
| quality/profile_distributions.json | Additional linear and focused histograms, tail counts, independent inlier endpoints and top categories |

Pipeline runs verify and maintain the supplement. For a legacy completed profile without a supplement, the standalone command remains available in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m datarefine.profiling_bins
.\.venv\Scripts\python.exe -m datarefine gui
```

The generator uses the existing CSV validator, SHA-256 helper, profile fences and profiler chunk size. It streams six fields, excluding Customer ID and InvoiceDate. Category counters have a 100,000-value limit per field. Ties retain source order. It checks the raw identity before and after scanning, verifies totals and whiskers, and replaces one sibling file atomically. Two runs produced identical bytes. New successful manifests include the supplement alongside the original 40 report outputs. A stale supplement blocks display until refreshed.

## Statistical definitions

**Completeness.** A blank is an empty serialized CSV field. Whitespace and literal NA remain data. Only Customer ID and Description have blanks in this profile. With that condition checked, the multiple-blank count is exactly the intersection. Subtract the intersection from each marginal for the two exclusive groups. Complete rows equal total rows less the union. A different missingness schema requires new joint aggregates. Missing customer IDs limit customer analysis while leaving other line measures useful.

| Description | Customer present | Customer blank |
| --- | ---: | ---: |
| Present | 824,364 | 238,625 |
| Blank | 0 | 4,382 |

All four shares use the 1,067,371 raw lines. Total missing cells are 247,389. The number of affected lines is 243,007.

**Repeats.** Exact comparison includes all eight serialized fields. There are 34,335 later occurrences and 1,033,036 first or unique lines. Separately, 42,638 repeated invoice and stock-code pairs cover 88,585 lines. These populations overlap. Repeated transactions can be legitimate. The existing default cleaning policy flags and retains them.

**Numeric distributions.** The original profiler uses the full valid observations, NumPy linear percentile interpolation and sample standard deviation with denominator n − 1. Quantity is in units per line. Price is in GBP (£) per item. Signed logarithm coordinates are transformed values. Linear prices and observed whiskers use sterling. The display rounds statistical summaries to three decimals and percentages to two. Very small positive chart shares display below 0.01%. The numerical source retains its floating-point precision. Hover boundaries are displayed to five decimal places. Bin populations are exact counts.

The signed scale uses sign(x) × ln(1 + |x|), including negative observations and zero. The original signed and supplemental linear histograms have 80 equal-width bins on their respective axes. The focused display uses 36 equal-width bins across the inclusive fence interval. Bins are left-closed and right-open except the final bin, which includes its upper edge. Zoom selects whole bins. Excluded counts include both off-screen bins and observations outside the chosen mode. Summary statistics always use all valid raw values.

**IQR screening.** IQR = Q3 − Q1. The lower and upper fences are Q1 − 1.5 × IQR and Q3 + 1.5 × IQR. Only strictly outside observations are flagged. The box spans Q1 to Q3 with a median line. Whiskers are the smallest and largest observed values inside the fences. The supplement independently reconciles these endpoints. No outlier points are sampled or plotted individually.

| Raw field | Fences | Observed whiskers | Below | Above | Flagged |
| --- | --- | --- | ---: | ---: | ---: |
| Quantity | −12.5 to 23.5 | −12 to 23 | 4,459 | 112,030 | 116,489 |
| Price | −3.10 to 8.50 | 0 to 8.50 | 5 | 68,100 | 68,105 |

A price of 8.50 lies on the upper fence and is retained as an inlier. Reversals, administrative adjustments and bulk orders can be extreme. Outlier flags provide review criteria without changing validity or transaction classification.

**Fields and categories.** CSV fields are read as strings. Logical interpretations come from the raw profile. Unique share means distinct nonblank values divided by nonblank lines. Frequency charts show the eight largest groups and the residual. No customer-specific frequency chart is produced. Exact raw spelling yields 5,305 stock codes. Trimming in processing accounts for the separate 5,304 product dimension. Countries measure line concentration. The United Kingdom contributes 981,330 lines, 91.94% of the raw total.

**Time and quality.** Monthly and hourly totals independently reconcile with valid timestamps. The first timestamp is 2009-12-01 07:45:00 and the last is 2011-12-09 12:50:00. Boundary months are marked as potentially incomplete, including the first day starting after midnight. C-prefix and negative-quantity counts overlap. Nonstandard stock codes fail the raw five-digit plus optional letter pattern. A code may legitimately have multiple descriptions. Clear applies only to the stated check. Accuracy remains unassessed without independent truth. No composite score is calculated.

## Verification boundaries

Only validated scalar fields, bounded labels and aggregate arrays reach QML. The approved file reader enforces a 512,000-byte limit, project containment and link checks. The supplement has a 64,000-byte canonical payload ceiling. Its embedded checksum detects corruption and binds the raw profile and source identities. Local hashes cannot authenticate coordinated replacement of reports and their manifests. Use a trusted checkout. Inspection shows safe summaries rather than rendering arbitrary file contents.

See [GUI test measurements](GUI_TESTING.md#phase-13-observations) and [architecture](GUI_ARCHITECTURE.md). Browser gestures have not been exhaustively tested with assistive technology. The charts assume this dataset's schema and complete finite Quantity and Price columns. Profiling excludes processed comparisons, cleaning execution and database edits.

