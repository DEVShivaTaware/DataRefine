# Data Quality Assessment — Online Retail II

This assessment uses `reports/quality/quality_profile.json`, generated from the unchanged CSV. Counts and percentages below are computed from that report. They are proposals for the next approved cleaning phase, not applied rules.

**Denominator for every affected-record percentage:** 1,067,371 transaction rows. A row may appear in several issues; issue counts must not be summed.
**Severity:** High affects core metrics, Medium requires explicit treatment, Review is a screening signal, and Low has narrower impact.

## DQ-01 — Customer identifier is blank.

- **Affected column:** Customer ID
- **Affected records:** 243,007 (22.7669% of all rows)
- **Severity:** High
- **Potential business impact:** Customer-level retention and cohort measures cannot identify these rows.
- **Recommended strategy:** Retain for transaction-level analysis; exclude only from metrics requiring a known customer. Do not invent an ID.
- **Justification:** A transaction can still have an invoice, product, quantity, price, and date without a customer ID.
- **Remaining uncertainty:** Whether an external system can recover the customer is unknown.

## DQ-02 — Product description is blank.

- **Affected column:** Description
- **Affected records:** 4,382 (0.4105% of all rows)
- **Severity:** Medium
- **Potential business impact:** Product-name reporting may be incomplete.
- **Recommended strategy:** Review stock-code mappings; fill only where a validated, stable single description exists, retaining lineage.
- **Justification:** 3,062 blank rows have one observed nonblank description for their stock code.
- **Remaining uncertainty:** A single observed mapping does not prove historical correctness.

## DQ-03 — An entire serialized transaction row repeats after an earlier occurrence.

- **Affected column:** All eight columns
- **Affected records:** 34,335 (3.2168% of all rows)
- **Severity:** Medium
- **Potential business impact:** Unexamined removal could understate sales volume or remove legitimate repeated purchases.
- **Recommended strategy:** Keep all rows until invoice-line semantics or external keys establish a deduplication rule.
- **Justification:** The count is based on exact equality of all eight CSV fields.
- **Remaining uncertainty:** The dataset has no unique line identifier to prove whether repeats are errors.

## DQ-04 — Quantity is negative.

- **Affected column:** Quantity
- **Affected records:** 22,950 (2.1501% of all rows)
- **Severity:** High
- **Potential business impact:** Returns, cancellations, and adjustments can affect revenue and unit metrics differently.
- **Recommended strategy:** Separate event categories using invoice prefix and business context; preserve all source rows.
- **Justification:** 19,493 negative-quantity rows have a C-prefix invoice; 3,457 do not.
- **Remaining uncertainty:** A C prefix and a negative quantity do not by themselves prove the event subtype.

## DQ-05 — Unit price is zero.

- **Affected column:** Price
- **Affected records:** 6,202 (0.5811% of all rows)
- **Severity:** Medium
- **Potential business impact:** Free products, administration, or data errors may distort revenue and product metrics.
- **Recommended strategy:** Keep and label zero-price lines for review; decide metric inclusion by documented use case.
- **Justification:** Among zero-price rows, 4,382 lack descriptions and 3,457 have negative quantity.
- **Remaining uncertainty:** The dataset alone does not distinguish gifts from administrative or erroneous entries.

## DQ-06 — Unit price is negative.

- **Affected column:** Price
- **Affected records:** 5 (0.0005% of all rows)
- **Severity:** Medium
- **Potential business impact:** Financial adjustments may be mistaken for merchandise sales.
- **Recommended strategy:** Review invoice and stock-code context; keep these lines in a separate analytical category until validated.
- **Justification:** All 5 negative-price rows have a blank customer ID.
- **Remaining uncertainty:** The available fields do not establish whether these are valid adjustments.

## DQ-07 — Description has leading or trailing whitespace.

- **Affected column:** Description
- **Affected records:** 213,035 (19.9589% of all rows)
- **Severity:** Medium
- **Potential business impact:** Unnormalized labels can split product groups or cause failed joins.
- **Recommended strategy:** If approved, normalize a derived description field and log the change; retain the raw text.
- **Justification:** Whitespace is measured against the unmodified CSV string.
- **Remaining uncertainty:** Whitespace may be intentional in rare descriptions; no rows have been changed.

## DQ-08 — Stock code has more than one observed nonblank description.

- **Affected column:** StockCode / Description
- **Affected records:** 425,126 (39.8293% of all rows)
- **Severity:** Medium
- **Potential business impact:** A blind description fill or product grouping can mislabel transactions.
- **Recommended strategy:** Review code-level histories and only use unambiguous mappings for any later fill.
- **Justification:** 1,232 stock codes have multiple descriptions.
- **Remaining uncertainty:** Some variation may be spelling, packaging, or a genuine product change.

## DQ-09 — Quantity is outside the full-data 1.5×IQR fences.

- **Affected column:** Quantity
- **Affected records:** 116,489 (10.9136% of all rows)
- **Severity:** Review
- **Potential business impact:** Bulk orders and reversals can produce valid extreme values.
- **Recommended strategy:** Flag for investigation; do not trim or drop using IQR alone.
- **Justification:** Fences are -12.5 to 23.5.
- **Remaining uncertainty:** The distribution mixes positive sales and negative events, so IQR is a screening signal only.

## DQ-10 — Price is outside the full-data 1.5×IQR fences.

- **Affected column:** Price
- **Affected records:** 68,105 (6.3806% of all rows)
- **Severity:** Review
- **Potential business impact:** Fees, premium products, and adjustments can be legitimate extremes.
- **Recommended strategy:** Flag for investigation; do not cap or remove automatically.
- **Justification:** Fences are -3.1 to 8.5.
- **Remaining uncertainty:** IQR does not distinguish merchandise from administration.

## DQ-11 — Stock code fails a five-digit-plus-optional-letter pattern.

- **Affected column:** StockCode
- **Affected records:** 7,466 (0.6995% of all rows)
- **Severity:** Review
- **Potential business impact:** Administrative codes and legitimate alternate product formats may need different analysis treatment.
- **Recommended strategy:** Review aggregated code frequencies and definitions before assigning product or fee classes.
- **Justification:** 68 distinct codes meet this heuristic; examples are aggregated in the JSON profile.
- **Remaining uncertainty:** The pattern is a heuristic and also flags some valid product codes.

## DQ-12 — An invoice and stock code combination appears on multiple rows.

- **Affected column:** Invoice / StockCode
- **Affected records:** 88,585 (8.2994% of all rows)
- **Severity:** Review
- **Potential business impact:** Line-level aggregation could double-count or incorrectly merge separate events.
- **Recommended strategy:** Retain separate rows until line semantics and timestamps are reviewed.
- **Justification:** 42,638 distinct pairs repeat; this is broader than exact-row duplication.
- **Remaining uncertainty:** Repeated pairs can be legitimate transaction lines.

## DQ-13 — Description matches a suspicious placeholder token.

- **Affected column:** Description
- **Affected records:** 122 (0.0114% of all rows)
- **Severity:** Low
- **Potential business impact:** Product-name analysis may treat placeholders as real products.
- **Recommended strategy:** Review tokens before converting them to missing values in a derived field.
- **Justification:** The token list and matching rule are documented in the JSON profile.
- **Remaining uncertainty:** A short token can occasionally be a legitimate product label.

## Reconciled checks without a confirmed issue

The profile found 0 invalid nonblank dates, 0 invalid nonblank quantities, and 0 invalid nonblank prices. It found 0 invoices with multiple nonblank customers and 0 invoices with multiple countries.

The profile does not establish whether country names are semantically equivalent across languages, whether a repeated row is a duplicate business event, or whether a zero/negative price is valid. No destructive cleaning policy is finalized here.
