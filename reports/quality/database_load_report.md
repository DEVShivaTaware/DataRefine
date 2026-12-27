# DataRefine Database Load Report

**Outcome:** already_loaded. Run `a1b577f3bd804d29abb4c80ea076380f` loaded or verified 1,067,371 processed lines against audit `c8a0b6754f5d4166a7e47520d9c5b66b`.

## Identity and schema

Processed SHA-256: `b5c671438fad29b3c877e2d5a8374c6841129c3b37eb346abd2dbe4f9c810c0f`. Schema version: `005_grant_temp_staging.sql`. Duplicate policy: `flag`.

## Row and dimension reconciliation

Processed lines: 1,067,371; database lines: 1,067,371. Customers: 5,942; products: 5,304; invoices: 53,628. Full-field mismatches: 0.

## Financial reconciliation

Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue.

Processed and database signed line amounts: £19,287,250.568 and £19,287,250.568; difference £0.000. Positive amount: £20,972,968.138; negative amount: -£1,685,717.570; zero-amount lines: 6202.

## Quality flags and classifications

- `description_imputed`: 3,140
- `has_cancellation_prefix`: 19,494
- `has_negative_price`: 5
- `has_negative_quantity`: 22,950
- `has_zero_price`: 6,202
- `has_zero_quantity`: 0
- `is_administrative_candidate`: 7,465
- `is_exact_duplicate`: 34,335
- `is_placeholder_description`: 122
- `is_price_outlier`: 68,105
- `is_quantity_outlier`: 116,489
- `missing_customer`: 243,007
- `missing_description`: 1,242

### Candidate classifications

- `ambiguous_event`: 6,050
- `cancellation_candidate`: 19,493
- `negative_price_adjustment`: 5
- `sale_candidate`: 1,035,621
- `zero_price_event`: 6,202

## Timing and storage

Initial committed load: 167.135 seconds; 6386.27 records per second.

- input_validation: 47.935 seconds
- staging_load: 20.439 seconds
- customer_load: 0.000 seconds
- product_load: 0.000 seconds
- invoice_load: 0.000 seconds
- transaction_item_load: 0.000 seconds
- reconciliation: 13.176 seconds
- total: 81.804 seconds
- application_table_bytes: 271,589,376 bytes
- application_index_bytes: 257,695,744 bytes
- database_total_bytes: 537,556,659 bytes

## Idempotency and limitations

An identical successful dataset is verified and skipped on repeat execution. A different processed checksum or policy is rejected without replacing existing rows.

- Signed line amount is not final revenue.
- Product reference descriptions are null for conflicting or missing evidence.
- A changed processed dataset requires an explicit replacement or incremental policy.
