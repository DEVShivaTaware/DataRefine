# DataRefine Visualization and Executive Reporting

Run from PowerShell after Phase 5 SQL analysis:

```powershell
.\.venv\Scripts\python.exe scripts\generate_visualizations.py
```

The command reads the eight approved analytical CSVs and `analysis_summary.json`. The SQL analysis summary binds each CSV by SHA-256. Visualization validation checks all eight schemas and numeric fields; the processed checksum, audit run ID, database loading run ID, row count, and exact signed amount must still match the read-only analyst database connection. Monthly, country, product, customer, RFM, and concentration totals are rechecked before any output is published. A stale or altered CSV is rejected.

The command stages outputs under `reports/`, verifies image formats, 300-DPI PNG metadata, one-page A4 PDF structure, and output checksums, then replaces the fixed approved report paths. If publication fails, previously valid files are restored. The manifest uses SHA-256 of `analysis_summary.json` bytes as the analysis run identifier because Phase 5 has no separate run-ID field. It also records a unique visualization run ID, database and audit IDs, input and output checksums, dimensions, durations, definitions, and limits.

Three charts are published as both PNG and SVG in `reports/charts/`: monthly gross/cancellation/net candidate sales, top-ten product gross/net performance, and cumulative product gross concentration. The same validated aggregates generate `reports/analysis/executive_findings.md` and a one-page A4 `executive_findings.pdf`. The PDF uses Matplotlib's installed PDF backend, so Phase 6 adds no package dependency. `notebooks/03_business_analysis.ipynb` reuses the validation and chart functions without changing published charts.

Repeat execution with identical inputs preserves chart ordering, calculated annotations, and report findings. Matplotlib PNG/SVG metadata is controlled to make chart bytes stable in this environment; the manifest's run ID and measured durations change for each execution. Rendering libraries or font changes can change image bytes without changing the numerical results. The ignored `logs/executive_pdf_preview.png` is generated from the same figure as the PDF for visual inspection.

Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue.

Cancellation candidates are not matched to original purchases, and the first and last reporting months are partial. Missing customer IDs, exact repeats, and outliers retain the Phase 3 and Phase 5 treatments. See `BUSINESS_METRICS.md` for exact populations and denominators.
