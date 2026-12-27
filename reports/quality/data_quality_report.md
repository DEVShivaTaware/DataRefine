# DataRefine Data Quality Audit

## Executive summary

Audit **passed** for cleaning run `8c6dc4f975224a61ab8b742d7b34f5f1`. 1067371 raw rows yielded 1067371 retained, 0 removed, and 0 quarantined rows. Signed line amounts reconcile exactly; these amounts are not final revenue.

## Dataset overview

Source SHA-256: `05086ff204eaa3333090a82e6a02cd3eee881ebbb0264eff4a8730cdf81b3dd1`. Processed SHA-256: `b5c671438fad29b3c877e2d5a8374c6841129c3b37eb346abd2dbe4f9c810c0f`. Processed schema has 25 columns and 1067371 rows.

## Cleaning methodology

The cleaning run used `flag` for exact source duplicates and an IQR multiplier of 1.5. The audit independently scanned original, processed, and rejected CSVs. Operation counts are aggregate and may overlap across steps. Each cleaning log timestamp records when the operation metadata was captured after the run; per-step durations come from the cleaning engine.

## Before-and-after comparison

| Metric | Raw | Processed | Change | Interpretation |
| --- | ---: | ---: | ---: | --- |
| records | 1067371 | 1067371 | 0 | Quarantine and removal are shown separately |
| missing_descriptions | 4382 | 1242 | -3140 | Some blanks are conservatively recovered |
| missing_customer_identifiers | 243007 | 243007 | 0 | Missing IDs are intentionally retained |
| text_normalization_candidates | 247907 | 0 | -247907 | Normalized values are idempotent |
| exact_duplicate_flags | 34335 | 34335 | 0 | Duplicates are intentionally flagged under default policy |
| invalid_dates | 0 | 0 | 0 | Invalid essential values are quarantined |
| invalid_numeric | 0 | 0 | 0 | Malformed numeric rows are quarantined |
| quantity_outliers | 116489 | 116489 | 0 | Outliers are intentionally retained and flagged |
| price_outliers | 68105 | 68105 | 0 | Outliers are intentionally retained and flagged |
| direct_customer_identifiers | 824364 | 0 | -824364 | Direct identifiers are replaced by HMAC keys |
| signed_line_amount | £19,287,250.568 | £19,287,250.568 | £0.000 | Difference is allocated to removed and quarantined rows; not final revenue |

## Missing value handling

Descriptions recovered: 3140 of 4382 blank source descriptions (71.66%). 1242 remain blank in processed output. Missing customer identifiers in processed output: 243007.

## Duplicate policy and financial impact

Original exact repeats: 34335. The flag policy retains 1067371 valid rows with signed amount £19,287,250.568; removal retains 1033036 with signed amount £18,855,533.698. Signed difference: £431,716.870. Repeats may be legitimate.

## Text normalization results

Raw rows requiring documented normalization: 247907; remaining processed rows: 0.

## Date and numeric validation

Invalid raw dates: 0; invalid raw numeric rows: 0; malformed monetary rows: 0. Invalid essential rows are quarantined.

## Outlier handling

Quantity flags: 116489; price flags: 68105. Values are retained without clipping.

## Transaction classification

- `ambiguous_event`: 6050
- `cancellation_candidate`: 19493
- `negative_price_adjustment`: 5
- `sale_candidate`: 1035621
- `zero_price_event`: 6202

## Customer privacy protection

The processed output contains 5942 distinct HMAC customer keys and no original Customer ID column. Missing IDs remain null. Pseudonymization does not guarantee anonymity.

## Row reconciliation

1067371 = 1067371 + 0 + 0. Output lineage identifiers and source positions are unique; original duplicate flags match the eight-column source definition.

## Financial reconciliation

Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue.

Raw valid signed amount £19,287,250.568 = processed £19,287,250.568 + removed £0.000 + quarantined £0.000; difference £0.000. Rows with malformed Quantity or Price have no computable amount and are excluded from this monetary equation while remaining in row reconciliation.

## Data quality indicators

| Indicator | Numerator | Denominator | Percentage | Definition |
| --- | ---: | ---: | ---: | --- |
| data_retention | 1067371 | 1067371 | 100.00 | Retained processed rows / raw rows |
| missing_description_recovery | 3140 | 4382 | 71.66 | Output rows with an imputed description / raw blank descriptions among output positions |
| essential_field_completeness | 1067371 | 1067371 | 100.00 | Processed rows with all essential fields / processed rows |
| valid_date | 1067371 | 1067371 | 100.00 | Raw rows with valid explicit InvoiceDate / raw rows |
| valid_numeric | 1067371 | 1067371 | 100.00 | Raw rows with valid Quantity and Price / raw rows |
| unique_lineage_identifier | 1067371 | 1067371 | 100.00 | Unique output line IDs / all output rows |
| text_normalization_coverage | 247907 | 247907 | 100.00 | Output positions that required source text normalization and no longer require it / output positions that required it |
| duplicate_flag | 34335 | 1067371 | 3.22 | Retained rows flagged as original eight-column repeats / retained rows |
| quantity_outlier | 116489 | 1067371 | 10.91 | Retained rows with quantity IQR flag / retained rows |
| price_outlier | 68105 | 1067371 | 6.38 | Retained rows with price IQR flag / retained rows |
| customer_identification | 824364 | 1067371 | 77.23 | Retained rows with a nonblank pseudonymous customer key / retained rows |
| privacy_transformation | 824364 | 824364 | 100.00 | Output rows with nonblank original customer ID replaced by HMAC / output rows with nonblank original customer ID |

## Remaining limitations

- Source workbook provenance cannot be independently confirmed without a publisher checksum.
- Exact repeated source rows may be legitimate transactions.
- Description recovery depends on a conservative observed mapping and may not establish historical truth.
- Missing customer IDs and IQR outliers are intentionally retained.
- HMAC pseudonymization does not guarantee anonymity.
- Signed line amount is not final revenue.

## Audit conclusion

Status: **passed**. The checks passed for the exact source and processed checksums above. This report describes one cleaning run and cannot certify the business meaning of candidate events or final revenue.
