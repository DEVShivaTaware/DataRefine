# Online Retail II Quality Profile

Source: `online_retail_ii.csv` (SHA-256 `05086ff204eaa3333090a82e6a02cd3eee881ebbb0264eff4a8730cdf81b3dd1`).
Profiled at 2026-12-19T01:26:25.521651+00:00.

Rows: **1,067,371**. Columns: **8**.
Rows with any blank field: **243,007**.
Rows with all fields blank: **0**.
Repeated rows after first occurrence: **34,335**.

## Column summary

| Column | Logical type | Blank fields | Blank % of rows | Distinct nonblank values |
| --- | --- | ---: | ---: | ---: |
| `Invoice` | identifier text | 0 | 0.000% | 53,628 |
| `StockCode` | identifier text | 0 | 0.000% | 5,305 |
| `Description` | text | 4,382 | 0.411% | 5,698 |
| `Quantity` | whole number | 0 | 0.000% | 1,057 |
| `InvoiceDate` | date and time | 0 | 0.000% | 47,635 |
| `Price` | number | 0 | 0.000% | 2,807 |
| `Customer ID` | identifier text | 243,007 | 22.767% | 5,942 |
| `Country` | text | 0 | 0.000% | 43 |

## Date and transaction signals

Invoice date range: **2009-12-01T07:45:00** to **2011-12-09T12:50:00**.
Invalid nonblank dates: **0**.
Invoice rows with a C prefix: **19,494**.
Negative quantity rows: **22,950**; zero quantity rows: **0**.
Negative price rows: **5**; zero price rows: **6,202**.
Invalid nonblank quantity values: **0**; invalid nonblank price values: **0**.

## Interpretation

These are observed quality signals, not cleaning decisions. A C prefix is a cancellation proxy; negative quantity alone does not prove a return. Blank means an empty CSV field. Duplicates match all eight CSV fields exactly. The raw CSV was not modified. See `quality_profile.json` for all counts and definitions.

## Structural and text quality

Eight string columns use **503,012,775 bytes** in summed Pandas deep memory across chunks, excluding index and processing overhead.
Rows with at least two blank fields: **4,382**.

| Text column | Outer whitespace rows | Repeated internal whitespace rows | Placeholder rows |
| --- | ---: | ---: | ---: |
| `Invoice` | 0 | 0 | 0 |
| `StockCode` | 1 | 0 | 0 |
| `Description` | 213,035 | 48,398 | 122 |
| `Customer ID` | 0 | 0 | 0 |
| `Country` | 0 | 0 | 0 |

Stock codes with multiple nonblank descriptions: **1,232**. Blank description rows with a single observed description for their stock code: **3,062**; this is a candidate for review, not proof of the correct description.
Country spelling/case variant groups: **0**.

## Numerical description and IQR outliers

IQR fences are Q1 − 1.5 × IQR and Q3 + 1.5 × IQR, calculated across all valid values. Outliers are counted, not removed. Standard deviation uses the sample formula.

| Column | Mean | Median | Std. dev. | Q1 | Q3 | 1st pct. | 99th pct. | Lower fence | Upper fence | Outliers |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Quantity` | 9.939 | 3.000 | 172.706 | 1.000 | 10.000 | -3.000 | 100.000 | -12.500 | 23.500 | 116,489 |
| `Price` (GBP, £) | 4.649 | 2.100 | 123.553 | 1.250 | 4.150 | 0.210 | 18.000 | -3.100 | 8.500 | 68,105 |

## Date and business integrity

Observed ISO date-time fields: **1,067,371**; date-only fields: **0**; other nonblank formats: **0**.
Monthly, weekday, and hourly row counts are in the JSON report.
Unique invoices: **53,628**; stock codes: **5,305**; identifiable customers: **5,942**; countries: **43**.
Invoices with multiple nonblank customers: **0**; multiple countries: **0**.
Repeated invoice/stock-code combinations: **42,638** pairs covering **88,585** rows.
Rows with nonstandard stock codes: **7,466** under the documented five-digit-code heuristic; these are not automatically invalid.
C-prefix rows with negative quantity: **19,493**.
Price sign intersections and top aggregate country/code counts are in the JSON report.


Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue.
