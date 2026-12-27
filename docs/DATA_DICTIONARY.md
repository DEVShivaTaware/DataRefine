# Online Retail II Data Dictionary

## Overview and source

This project uses the UCI [Online Retail II dataset](https://archive.ics.uci.edu/dataset/502/online+retail+ii), attributed to Daqing Chen. UCI describes transactions from a UK-based non-store retailer over two years. The dataset is licensed under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/) (CC BY 4.0). The original workbook in this project is `data/raw/online_retail_II.xlsx`. It is preserved unchanged.

UCI publishes the workbook as `online_retail_II.xlsx` inside its [official download archive](https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip). The local workbook's SHA-256 and file size are recorded in `reports/quality/dataset_metadata.json`. UCI does not publish a reference checksum on the dataset page, so the local checksum documents preservation during this run, not byte-for-byte provenance from UCI.

## Observed workbook structure

The actual workbook contains two transaction worksheets with the same eight headers:

| Worksheet | Data records |
| --- | ---: |
| `Year 2009-2010` | 525,461 |
| `Year 2010-2011` | 541,910 |
| **Combined** | **1,067,371** |

These counts were produced by the conversion run, excluding each worksheet's header row. The generated CSV has the same combined data-row count. No transaction data is displayed here.

## Columns

The names below are the **actual workbook headers**. UCI's description uses `InvoiceNo`, `UnitPrice`, and `CustomerID` for the corresponding concepts; the converter retains the workbook's `Invoice`, `Price`, and `Customer ID` names.

| Workbook column | Expected source type | Business meaning |
| --- | --- | --- |
| `Invoice` | Identifier, text or whole number | Invoice or transaction number; a `C` prefix may indicate a cancellation. |
| `StockCode` | Identifier, text or whole number | Product code. |
| `Description` | Text | Product name or description. |
| `Quantity` | Whole number | Number of units on the transaction line. |
| `InvoiceDate` | Excel date/time | Date and time of the invoice. Serialized in ISO date/time form without adding a timezone. |
| `Price` | Number | Unit price in pounds sterling (GBP, £) according to [UCI’s variable dictionary](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii). The workbook has no separate currency column. Acquisition preserves the numeric price without conversion. |
| `Customer ID` | Identifier, text or whole number | Customer number; may be missing. |
| `Country` | Text | Customer's country of residence. |

Identifier values are written as CSV text, retaining stored text casing and leading zeros. Excel date/time values are serialized consistently; the converter does not infer a timezone. CSV has no inherent column types, so downstream reads should explicitly treat identifiers as text.

## Quality and privacy considerations

**Potential concerns:** cancellation and return handling, unusual quantities or prices, inconsistent product descriptions, and missing customer identifiers. The later cleaning policy documents their treatment. Conversion preserves the source records and values.

**Confirmed in Phase 2:** The [quality profile](../reports/quality/quality_profile.md) reports 243,007 blank `Customer ID` fields, 4,382 blank `Description` fields, and 34,335 repeated rows after their first occurrence. Other observed signals and their exact definitions are in that report. They are not cleaning decisions.

`Customer ID` is an identifier. Keep the workbook and CSV local, avoid transaction samples in logs or documentation, and do not commit raw data. The approved cleaning stage replaces nonblank identifiers with HMAC pseudonyms and leaves blanks null; see [CLEANING_POLICY.md](CLEANING_POLICY.md).

## Acquisition and conversion

From PowerShell in the project root:

```powershell
.\.venv\Scripts\python.exe scripts\acquire_dataset.py
```

The script reuses `data/raw/online_retail_II.xlsx` when present. If absent, it downloads the official ZIP and extracts only the expected workbook. If downloading fails, open the [UCI dataset page](https://archive.ics.uci.edu/dataset/502/online+retail+ii), use **Download**, extract `online_retail_II.xlsx`, and place it unchanged in `data/raw/`; then rerun the script. The conversion validates the workbook and writes `data/raw/online_retail_ii.csv` via a temporary file. It validates the CSV before publishing it and writes observed metadata to `reports/quality/dataset_metadata.json`.

The default maximum input size is 100 MiB; `DATAREFINE_MAX_INPUT_FILE_SIZE_MB` can set a positive integer limit in a local `.env`. The workbook, CSV, and local log are excluded from Git.
