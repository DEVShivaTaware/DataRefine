# Data Cleaning dashboard

Launch `.\.venv\Scripts\python.exe -m datarefine gui` in the checkout.
Choose **Data Cleaning**. The page describes one completed flag-policy run.
Refresh rereads reports. It never launches the pipeline, changes a rule, or
recalculates the source dataset. The timestamp marks metadata capture in UTC.
The run prefix identifies cleaning separately from audit and database loading.

## Reading the dashboard

- **Overview** shows the input population, retained lines, recovery, text
  changes, repeat flags and signed difference. Review signals overlap.
- **Comparison** switches between completeness, flags and text. Scroll for
  the full table. Change is processed minus raw. Relative change divides by
  the original value and is undefined at zero. Hover over shortened cells.
- **Operations** shows the 14 engine steps in recorded order. Expand a step
  for its rule, justification, population, flags, modifications, duration
  and capture time. The shared timestamp cannot establish individual start
  times. Durations come from engine measurements. Affected lines may appear
  in several steps.
- **Recovery** partitions original blanks. Only eligible product-like codes
  with one consistent observed description support inference. The inferred
  text lacks independent ground truth. Missing IDs have no comparable basis
  for recovery and stay null.
- **Duplicates** compares actual flag results with the existing remove
  simulation. Repeated rows across all eight raw fields after the first can
  represent legitimate events. Error would stop processing on detection.
- **Text** separates affected lines from edits by field. The whitespace
  example is synthetic. Outer and repeated internal whitespace can coincide.
- **Classes** offers a donut, counts and selectable rule descriptions.
  Negative price takes precedence, followed by zero quantity, zero price,
  cancellation logic, remaining negative quantities and administrative
  candidates. Each line has one classification. Independent flags can overlap.
- **Outliers** uses the original quartiles and the strict outside test at
  Q1 − 1.5 × IQR and Q3 + 1.5 × IQR. Bulk purchases and reversals can be
  legitimate. Values remain intact.
- **Privacy** shows the conceptual path from workbook through raw CSV,
  profiling, normalization, flagging, pseudonymization, processed CSV,
  independent audit, PostgreSQL and analysis. This order conveys dependencies.
  The stage transitions do not measure execution. Deterministic HMAC-SHA256
  keys allow linkage. Pseudonymized records still require access controls.
- **Financial** compares exact signed amounts in GBP (£) across all
  lines. The figures do not establish accounting revenue. Separate rows
  explain the hypothetical financial impact of duplicate removal.
- **Audit** searches step names, fields, issues and rules. Filter by category,
  cycle the sort order and expand rows. **Reports** shows selected evidence
  from approved artifacts. **Export CSV** saves only the matching steps.

## Evidence and trust boundary

The local pipeline run summary supplies the successful run status and report
digests. The page accepts the current full-retention flag policy with the
established operation catalog and IQR multiplier. A different policy, schema
or disposition requires a new reviewed contract. Freshness means agreement
with the local completed manifest. Local checksums cannot independently
authenticate a party that controls both reports and manifest.

| Evidence under reports | Use |
| --- | --- |
| quality/dataset_metadata.json, quality_profile.json, quality_profile.md and profile_distributions.json in the same folder | Existing raw profile validator, population, blanks, text signals, repeated rows and quartiles |
| quality/cleaning_operations.json and cleaning_log.csv | Rule catalog, observed counts, per-step durations, order and capture timestamp |
| quality/cleaning_summary.json and cleaned_profile.json | Audit status, retained population, quality indicators, privacy, classification, lineage and totals |
| quality/before_after_comparison.csv | Eleven measures reconstructed using the audit definitions. Essential completeness is separately derived from invalid field counts |
| quality/duplicate_policy_comparison.json | Flag and simulated removal populations and amounts |
| quality/database_load_summary.json and database_reconciliation.json | Load identity, fidelity, classification counts, flags and exact signed total |
| analysis/analysis_summary.json | Database and processed identities, audit ID and signed financial bridge |
| quality/data_quality_report.md | Companion document digest only. No Markdown or embedded code is rendered |

The provider checks the raw and processed identities separately, validates
the cleaning, audit and loading references, and reconstructs both CSVs before
projection. It uses Decimal with up to three fractional places for money.
Chart geometry uses JavaScript numbers. Final amount labels retain the
original strings. Percentages use the relevant population and display two
decimals, with a small-share indicator for positive classes below 0.01%.

Reports have fixed names and a 512,000-byte per-file limit. Only approved
aggregates reach QML. The viewer omits direct identifiers, pseudonyms,
private paths, key material and database configuration. Database evidence
here is historical. Live connectivity is separate. Missing, stale or invalid
inputs clear the snapshot and export records. Restore a consistent report
set and refresh. Never manually edit the manifest to bypass a mismatch.

CSV export uses a native save dialog and accepts 1–14 unique operation
numbers. Python reconstructs rows from its own snapshot, neutralizes formula
prefixes and rejects project destinations, links, shares and non-CSV names.
Existing files require confirmation. A same-directory temporary file is
published only after completion and destination recheck. Cancellation is
effective before publication. The export contains no transaction rows.

## Reconciliation of the local run

Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue.

| Measure | Observed result |
| --- | --- |
| Input → processed → database | 1,067,371 at each step, 100% retention, zero removed or quarantined |
| Essential fields | 1,067,371 complete on both sides. Zero invalid date or numeric rows |
| Missing descriptions | 4,382 → 1,242. Recovered 3,140 (71.66%), unresolved 28.34% |
| Missing IDs | 243,007 on both sides. 824,364 present lines, 5,942 distinct keys. Original ID column absent |
| Text needing normalization | 247,907 (23.23%) → 0. Description changed on 247,906 lines and stock code on one |
| Raw description signals | 213,035 outer spaces, 48,398 repeated spaces, 122 placeholders, 19 capitalization variant groups |
| Exact repeats | 34,335 flagged. Simulated removal retains 1,033,036 |
| Outliers | Quantity 116,489 outside −12.5 to 23.5. Price 68,105 outside −£3.100 to £8.500 |
| Joint flags | 183,909 distinct affected lines in the outlier operation. Inclusion-exclusion gives 685 with both flags |
| Signed amount | £19,287,250.568 across raw, processed and database. Difference £0.000 |
| Simulated removal only | £18,855,533.698, a reduction of £431,716.870 |

The mutually exclusive counts are 1,035,621 sale candidates, 19,493
cancellation candidates, 6,202 zero-price events, 6,050 ambiguous events
and 5 negative-price adjustments. Together they reconcile to 1,067,371.

Both the operation metadata and summary record **124.947 s** for cleaning.
The supplied 125.506 s differs by 0.559 s. No matching local report
established its origin. The audit duration is **98.150 s**.
See [GUI testing](GUI_TESTING.md#phase-14-observations) for measured
viewer timings, sample limitations and regression results.
