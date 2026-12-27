# DataRefine Cleaning Policy

Phase 3 produces a privacy-safe, lineage-preserving analytical CSV. Source files remain unchanged. Rules are deliberately conservative because the dataset has no unique transaction-line key or authoritative event labels. Every rule has aggregate outcomes in `reports/quality/cleaning_operations.json`.

## Order and source identity

1. Validate the raw CSV structure, size, row count, and SHA-256 against Phase 1 metadata and Phase 2 profile.
2. Read all eight source fields as CSV text. Generate `source_row_number` as the 1-based data-row position. Generate `transaction_line_id` as lowercase SHA-256 of the UTF-8 string `<source_csv_sha256>:<source_row_number>`. This excludes customer identifiers and gives exact repeated rows distinct line IDs.
3. Detect exact duplicates across the original eight CSV fields before any normalization.
4. Validate essential fields, normalize text and dates, recover safe descriptions, classify candidate events, flag outliers, and pseudonymize customer IDs.
5. Apply the selected duplicate policy, validate output schema and totals, reconcile every input row, and replace output files only after complete validation.

The order is fixed in `src/datarefine/cleaning/pipeline.py`. No row is deleted by default.

## Missing values and quarantine

- Blank `Customer ID` remains blank in the output `customer_key` and sets `missing_customer=true`. Transactions remain usable for transaction-level analytics; no customer ID is invented.
- Blank descriptions are normalized first. A description is recovered only when the exact trimmed stock code is product-like (five digits with at most one letter suffix) and every nonblank, non-placeholder normalized source description for that code agrees. Administrative-code candidates and ambiguous mappings are excluded. `description_imputed` records a fill; unresolved blanks remain null and set `missing_description=true`. Placeholder text is flagged but preserved pending review.
- `Invoice`, `StockCode`, `InvoiceDate`, `Quantity`, `Price`, and `Country` are essential. Missing or invalid values cause quarantine with a non-sensitive reason code. The rejected CSV has the same pseudonymized columns plus `quarantine_reason`; it never contains the original `Customer ID`.

The product-code pattern is a heuristic and excludes some legitimate alternate product codes. A single observed description mapping is evidence for review, not proof of historical correctness.

## Duplicates and totals

`flag` is the default: keep every valid row and mark repetitions after the first with `is_exact_duplicate=true`. `remove` excludes only exact repeated rows after the first. `error` stops before publishing any new output when a repeat appears. Repeated `Invoice`/`StockCode` pairs are never removed merely because the pair repeats. Exact duplicate rows may still be legitimate purchases, because there is no unique source line ID.

`duplicate_policy_comparison.json` compares valid-row counts and exact signed `line_amount` totals under `flag` and `remove`; quarantined rows are excluded from both. Totals are not final revenue and may change when business event definitions are approved. Output order always follows source order.

## Text, date, and numeric rules

- Invoice, stock code, and country receive edge trimming. A lowercase leading `c` on an invoice becomes `C`. Stock code leading zeros and suffixes remain text. Country names are not speculatively mapped.
- Description receives edge trimming and repeated whitespace collapse. Case is preserved because capitalization alone does not prove equivalent product names. The text rules are idempotent.
- Invoice dates must match `YYYY-MM-DD HH:MM:SS` or the same form with up to six fractional second digits. Ambiguous or invalid dates are quarantined. No timezone is added or converted.
- Quantity must be finite and integral; valid negative and zero values are retained. Price must be finite and is parsed with `Decimal`; valid zero and negative prices are retained and flagged. `line_amount` is the exact signed Quantity × Price and is not labelled final revenue. The source monetary value is not rounded.

## Candidate event precedence

Independent flags preserve cancellation prefix, negative/zero quantity, zero/negative price, and administrative-code signals. `transaction_type` uses this precedence:

1. Negative price → `negative_price_adjustment`.
2. Zero quantity → `zero_quantity_event`.
3. Zero price → `zero_price_event`.
4. C-prefix invoice with negative quantity → `cancellation_candidate`.
5. C-prefix invoice without negative quantity → `ambiguous_event`.
6. Negative quantity without C prefix → `non_cancellation_negative_quantity`.
7. Administrative-code candidate → `ambiguous_event`.
8. Otherwise → `sale_candidate`.

These names are candidates, not confirmations of a completed sale, return, fee, or invalid transaction. The administrative flag uses a five-digit-plus-optional-letter stock-code heuristic and never triggers deletion.

## Outlier reference population

Quantity and Price quartiles come from the verified **full raw CSV population**, including negative, zero, and repeated records. At the default multiplier 1.5, fences are calculated as Q1 − 1.5 × IQR and Q3 + 1.5 × IQR. They are derived from the profile at runtime, not hardcoded. `is_quantity_outlier` and `is_price_outlier` are independent flags; values are not clipped, winsorized, replaced, or dropped. The audit records unique rows with either flag plus separate and sign-specific counts. Full-population IQR is a screening rule, especially for mixtures of sales and reversals.

## Customer privacy and local setup

Nonblank original customer identifiers are replaced with HMAC-SHA256 using `CUSTOMER_HMAC_KEY`, a hex-encoded secret of at least 32 bytes loaded from the environment. Equivalent source ID strings get equivalent pseudonyms; leading zeros remain meaningful. The original `Customer ID` is absent from both outputs and all public reports. Missing identifiers remain null. No secret or customer-level row is logged.

When `.env` is absent, run `./.venv/Scripts/python.exe scripts/init_customer_key.py` from PowerShell. The script uses `secrets.token_hex(32)`, creates `.env` exclusively, and never prints or overwrites a key. `.env` is Git ignored. Pseudonymization reduces direct exposure but **does not guarantee anonymization**: transaction timing, locations, and products may still be identifying when combined with outside information.

## Reproducibility and limits

Run `./.venv/Scripts/python.exe scripts/clean_dataset.py` for the default flag policy, or add `--duplicate-policy remove` or `--duplicate-policy error`. The same verified source, options, and HMAC key produce identical processed and rejected CSV bytes. Audit timestamps and durations may differ. Quarantine, removal, and flag counts are reported separately; overlapping flags are never presented as distinct excluded rows.
