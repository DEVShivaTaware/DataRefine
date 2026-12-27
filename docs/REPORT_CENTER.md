# Reports Center

Choose Reports. Search by title, format or status, select a category and cycle sorting between name, file size and status. Choose an entry to preview it. Compact windows switch to a detail view with Back. Click a chart or PDF to change scale. Revalidate repeats the inventory checks. It does not regenerate reports or run the pipeline.

## Approved Online Retail II inventory

| Category | Published material |
| --- | --- |
| Data quality | Profile, assessment, cleaned profile, cleaning summary and operations, before/after and duplicate comparison, distribution supplement |
| Business analytics | SQL findings and the eight aggregate CSVs |
| Database | Load summary, load report and reconciliation |
| Visualizations | Three business and eight profiling PNGs |
| Executive | One-page PDF and Markdown |
| Pipeline & verification | Pipeline execution and run summaries, historical test, security and isolated benchmark summaries |

The 39 approved names exclude operational logs, database credentials, stage caches, row files and private exports. The inventory uses the pipeline version, processing ID and dataset fingerprint. Completion time is the pipeline timestamp. Individual dates are shown when supported by a report. Historical test and security summaries describe their own assessment periods and have no independently verified binding to the current dataset.

## Trust and privacy

The application reads at most 512,000 bytes per approved report, rejects links and junctions, and rechecks the pipeline generation before publication. Local SHA-256 checks establish consistency with local evidence. They cannot authenticate a coordinated replacement of the whole checkout and its manifests. Keep the checkout under trusted local ownership.

- Verified means the file matches its pipeline digest, its format checks passed and the dashboard snapshot reconciles.
- Unverified means there is no independently bound report hash. The current six entries show only limited summaries. The profiling supplement also checks its internal hash and raw profile identity. These entries cannot be exported.
- Missing, corrupted, incompatible and stale entries block access. A digest mismatch is corrupted. Invalid format, disallowed content or excessive size is incompatible. A failed upstream identity check can mark otherwise intact entries stale.
- Verified documents are read again on preview and export. A changed generation requires refreshing. Invalid inventory refreshes keep the previous model flagged when the manifest cannot be read.

Markdown and JSON are plain text capped at 32,000 preview characters. CSV uses the approved header, at most 10,000 records and 512 characters per cell, with the first 100 records previewed. PNG dimensions are bounded to 8,000 per side and 18 million pixels. Qt PDF rasterizes one local PDF 1.4 page. The application rejects recognized active PDF features. It never displays an interactive PDF browser. Format checks are not a general malware scanner. SVG is excluded because the project has equivalent PNGs and no trusted active-content sanitizer.

## Saving and refresh

Export uses a native local save dialog. Select a matching extension outside the checkout. Existing files require confirmation. A temporary sibling is checked before publication. A cancelled operation leaves the previous destination intact if cancellation precedes publication. Verified PDF, PNG, JSON and Markdown exports preserve the source bytes. Aggregate CSV exports include all approved rows and use UTF-8 with BOM, retaining decimal text and neutralizing formula prefixes. The SQL workspace separately exports only the current bounded result. Source reports are never edited.

A verified pipeline publication requests both initialized pages to reload. Each worker replaces its own snapshot atomically. The existing Pipeline Monitor remains the sole GUI execution surface. There is no standalone regeneration button because separate artifact replacement could invalidate the orchestrated identity. The isolated watcher prevalidates the new inventory and replaces selection after publication. New dataset families need their own category, schema, privacy and monetary contracts. Only the designated retail inbox supports watching.


## Isolated retail synchronization

During synchronization the old inventory remains available. The coordinator verifies the candidate manifest and expected files and switches the report root and inventory together. Select the new report again after publication. A stale preview cannot overwrite the new selection. See the [synchronization guide](REAL_TIME_SYNCHRONIZATION.md).

## Generic tables in Phase 19

Generic Reports displays a manifest inventory for the selected version. The source snapshot, approved schema, profile, processed rows, lineage, audit, database mapping and generated chart have individual SHA-256 digests. Source and processed files are private evidence. Generic Reports does not expose an arbitrary file opener or public download. Current saved chart preferences can differ from the chart stored at publication. The specialized retail inventory remains separate.
