# Processed and Rejected Data Dictionary

`data/processed/cleaned_retail.csv` contains valid retained transaction lines in original source order. `data/rejected/quarantined_retail.csv` has the same columns plus `quarantine_reason`. Blank CSV cells represent nulls. Both files are Git ignored and contain no original `Customer ID` column. The default duplicate policy is `flag`.

| Field | Logical type | Nullable | Definition and transformation |
| --- | --- | --- | --- |
| `transaction_line_id` | 64-character hex text | No | SHA-256 of verified source CSV checksum and 1-based source row position. |
| `source_row_number` | Positive integer | No | Original data-row position after the CSV header. |
| `invoice_number` | Text | No in processed | Trimmed `Invoice`; leading lowercase `c` becomes `C`. |
| `stock_code` | Text | No in processed | Trimmed `StockCode`; leading zeros and suffixes preserved. |
| `description` | Text | Yes | Whitespace-normalized `Description`; blank may be recovered from one reliable stock-code mapping. Case preserved. |
| `quantity` | Integer | No in processed | Validated finite integral `Quantity`, including negative and zero. |
| `invoice_date` | ISO date-time text, timezone naive | No in processed | Explicitly parsed `InvoiceDate`; original wall time retained. |
| `unit_price` | Decimal text | No in processed | Original finite `Price` text in GBP (£), without rounding or currency conversion. |
| `customer_key` | 64-character HMAC hex text | Yes | HMAC-SHA256 of nonblank source `Customer ID`; blank remains null. |
| `country` | Text | No in processed | Trimmed `Country`; no speculative mapping. |
| `line_amount` | Decimal text | No in processed | Exact signed quantity × price in GBP (£). This is a line amount, not audited revenue. |
| `transaction_type` | Candidate-category text | No in processed | Conservative precedence described in `CLEANING_POLICY.md`. |
| `missing_customer` | Boolean text | No | `true` when original customer ID is blank. |
| `missing_description` | Boolean text | No | `true` when description remains blank after recovery. |
| `description_imputed` | Boolean text | No | `true` only for an approved single-description mapping fill. |
| `is_placeholder_description` | Boolean text | No | `true` for a suspicious exact placeholder token; original text is preserved. |
| `is_exact_duplicate` | Boolean text | No | `true` for an original eight-column row repeated after its first occurrence. |
| `has_cancellation_prefix` | Boolean text | No | Invoice begins with `C` after prefix normalization. |
| `has_negative_quantity` | Boolean text | No | Valid quantity is less than zero. |
| `has_zero_quantity` | Boolean text | No | Valid quantity equals zero. |
| `has_zero_price` | Boolean text | No | Valid price equals zero. |
| `has_negative_price` | Boolean text | No | Valid price is less than zero. |
| `is_quantity_outlier` | Boolean text | No | Quantity is outside full-source IQR fences. |
| `is_price_outlier` | Boolean text | No | Price is outside full-source IQR fences. |
| `is_administrative_candidate` | Boolean text | No | Stock code fails the documented product-code heuristic; not definitive. |
| `quarantine_reason` | Pipe-separated reason codes | Rejected file only | Missing or invalid essential field names, without source values. |

Boolean text is lowercase `true` or `false`. Rejected rows may have blank essential fields and blank `line_amount` where arithmetic is impossible. They still carry a deterministic source line ID and a pseudonymous customer key when the source customer ID exists. See `CLEANING_POLICY.md` for policy decisions, precedence, and privacy limits.
