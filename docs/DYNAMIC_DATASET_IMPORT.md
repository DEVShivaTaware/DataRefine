# Import a generic table

From the checkout, run `.\.venv\Scripts\python.exe -m datarefine gui`. Choose **Import dataset**, then choose one local file or drop it onto the outlined zone. Use **Online Retail II** to return to the specialized workspace. Docker Desktop and the existing postgres:17.12-bookworm image are required for publication, not for preview.

1. For Excel, select a visible worksheet. For CSV, inspect the preview and adjust **Parser options** if necessary. Use **Preview again** after editing settings. Choose a name that contains no private information.
2. Review the first five displayed fields per column and the inference evidence from at most 200 records. The sample is from the beginning of the file. A sampled count is not the total. Duplicate headers stay in their original positions.
3. Correct types and roles independently. Explicitly mark confidential columns Sensitive or Excluded. Confirm the source represents a single currency before entering its three-letter code and approving additive use.
4. **Review full profile** computes diagnostics and a proposal in memory. Check all transformations and disposition counts. **Approve & import** requests confirmation before writing managed results. Allow time for the isolated database to start.
5. Open Overview, Dataset Explorer, Data Profiling, Data Cleaning, Pipeline Monitor, Database Explorer and Reports. Specialized business routes explain their availability. See [the library](DATASET_LIBRARY.md).

## Format contract

CSV supports UTF-8 with optional BOM, CP1252 and Latin-1. Automatic delimiter sniffing examines 16,384 characters and falls back to comma. Explicit comma, semicolon, tab and pipe are available. Select quoting, optional backslash escaping, header record 1–100, decimal point or comma, optional grouping separator, and pipe-separated literal missing tokens. Blank fields count separately. Quoted delimiters and line breaks are supported. Strict decoding and rectangular logical records are required. CSV monitoring additionally requires a terminal newline.

XLSX uses openpyxl read-only mode with links disabled and formulas visible to the validator. Formula and error cells in the selected sheet are rejected. Cached results are never substituted. Dates follow workbook typing, empty cells are null and merged regions only supply the stored anchor. Hidden sheets are omitted. No sheet combination or workbook monitoring occurs. Archive checks limit entry count, expansion and compression ratio, and reject detected macros, external resources, DTDs and embedded objects. Large shared strings and complex spreadsheets may exceed the supported envelope.

Only local CSV and XLSX files up to 32 MiB are accepted. Limits are 80 named columns, 200,000 records, 1.2 million cells and 4,096 characters per cell. A 512 MiB free workspace minimum applies. The generic limits do not apply to the established retail importer.

## Profile extension

The immutable Profile descriptors in datarefine.tabular describe format, schema, privacy, storage, analytics and synchronization. The route explicitly selects the retail or generic implementation. New profiles must supply a source contract, typed roles, deterministic policies, privacy-safe projections, database verification, compatible views and regression fixtures. A matching header alone never enables retail logic.
