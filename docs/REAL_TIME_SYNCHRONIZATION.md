# Retail CSV synchronization

## Run locally

Monitoring starts off. Open Pipeline Monitor from the sidebar or the sync indicator. Put a **separate** retail CSV at logs/retail-sync/inbox/retail.csv under the checkout. Create the inbox if needed. Never edit the source workbook or pipeline raw CSV. Select **Synchronize now** for one attempt or **Enable auto-sync** and confirm the source and cost. **Disable auto-sync** drops future requests. **Cancel sync** requests a safe stop of active work. History holds up to 20 attempts. The last verified isolated generation persists across restarts. Keep Docker available to reopen it.

The source contract is the original ordered eight-column header, UTF-8 with optional BOM, valid quoted CSV, a final newline, integer quantity, ISO local date and time with a space separator, and decimal GBP price with up to three fractional digits. Invoice, stock code and country are required. Preserve customer blanks. Each field is limited to 4,096 characters. The local input limit and the isolated 100 MiB limit both apply. Retail report validators require sufficient coverage for the established analyses. A syntactically valid tiny CSV can fail these checks. General-purpose imports are outside this feature.

## From save to screen

One QFileSystemWatcher follows the file and its parent. A three-second metadata check recovers missing events and reattaches after replacement. The single-shot 850 ms debounce coalesces bursts. During work a single pending bit requests a fresh look at the latest file. Producers should close a sibling temporary file before replacing retail.csv. A pause at a complete record boundary can look like a finished export. Same-size edits with restored timestamps and lost notifications require a manual check.

After one second of stable file identity, size and timestamps, the worker streams a new exclusive copy, flushes it and compares independent SHA-256 readings of both files and the source metadata. Transient instability, absence or access failure gets up to three attempts with 600 ms between attempts. Recovery instructions are in [the runbook](SYNCHRONIZATION_RECOVERY.md).

Only detection and identical-input reuse avoid work. Parsing and comparison stream complete records. Every changed source gets the full statistical, cleaning, database and report rebuild described in [dataset versioning](DATASET_VERSIONING.md). Prior results stay visible while processing. Check the generation and UTC verification time before reading them. The active monitor displays isolated results and hides original execution controls. External CLI runs retain their original root and lock. Their separate multi-file publication cannot be automatically adopted as an isolated generation.

## Reproduce the demonstration

Run `.\.venv\Scripts\python.exe scripts\demo_sync.py --confirm-isolated` with the GUI/test environment, verified source artifacts, Docker Desktop and a graphical Windows session. The script samples every fortieth record into a new private inbox, exercises recovery, append, edit, deletion, invalid input, restore and cancellation, then cycles eleven routes 65 times. It retires its own disposable workspace after the Qt event loop exits. Evidence remains local in logs/sync-evidence-&lt;id&gt;. Keep these screenshots private. Allow several minutes and several GiB of free disk space, including Docker storage.

## Observed Windows results

| Isolated change | Rows | Signed GBP | Gross candidate GBP | Net candidate GBP | Attempt seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 26,684 | 508,143.510 | 490,760.320 | 472,687.840 | 62.771 |
| Append 240 units at £75.125 | 26,685 | 526,173.510 | 508,790.320 | 490,717.840 | 61.682 |
| Edit to 170 units | 26,685 | 520,914.760 | 503,531.570 | 485,459.090 | 64.936 |
| Delete that line | 26,684 | 508,143.510 | 490,760.320 | 472,687.840 | 75.296 |

Attempt clocks include stability and staging through verification, before the pointer swap. Append classification took 0.324 s, edit 1.279 s and deletion 1.927 s. The initial strategy fingerprint took 0.116 s. Append database setup/load took 12.263/8.953 s, analysis 4.517 s, presentation 7.076 s and final pipeline verification 2.104 s. Publishing-to-Updated signals were 85–146 ms apart across four publications. Restored identical inputs took 1.945–2.169 s with revalidation. All eight analytical CSV checksums and the Overview values matched the baseline after deletion. Cleaning timelines include distinct operation timestamps. Across three independent workspaces every processed field matched after mapping each nonblank customer token to its order of first occurrence, preserving customer relationships across different HMAC keys.

A second session kept Monthly growth open while adding 480 units at £40 in May 2010. May gross growth moved from −12.1484% to 95.7716% and June from 18.5655% to −46.7943%. Relative to the start of the write, the native hint arrived at 11.62 ms, stability checking at 872.55 ms, capture at 1.896 s, publication start at 67.224 s, analytical delivery at 67.399 s, generation signal at 67.411 s and chart title acknowledgement at 68.291 s (25 ms sampling, same view). Counters can still be animating at acknowledgement. These observations are machine-specific. Candidate metrics are analytical classifications, not audited revenue.

A 100-row capture/hash/parse trial took 23/54/3 ms without stability delay. A separate 1,067,371-row copy took 0.385/0.456/9.983 s. Its independent isolated pipeline measured 531.780 s including database setup 13.548 s, loading 186.182 s, SQL 30.702 s, presentation 8.940 s and final verification 6.113 s. A subsequent all-reader verification took 2.607 s. The early trial wrapper incorrectly rejected the successful terminal event. Independent manifest and PostgreSQL checks verified £19,287,250.568 before disposal. The corrected event handler ran in the desktop demonstrations. The large trial measured the pipeline separately from capture and did not measure a million-row GUI publication.

No production activation or migration is required for isolated operation. Production cutover is unsupported. It would require separate approval, backup and restoration rehearsal, resource and permission review, and a generation-aware handoff for every CLI and database consumer. Do not point the inbox at production paths or reuse production credentials.

## Generic tables in Phase 19

The [generic library](DATASET_LIBRARY.md) has its own opt-in watcher. It follows only the selected CSV, binds the approved mapping and policies and rebuilds all compatible metrics. It does not redirect the retail inbox. The retail raw file and database remain unchanged. Excel reprocessing is manual.


## Phase 20 desktop settings and health

Settings → Synchronization changes the existing poll and debounce timers. Defaults are 3 seconds and 850 milliseconds. Slower checks can reduce idle work. Detection time excludes capture, validation, processing and publication. The session starts with watchers off even when resuming a dataset. Neither preference migration nor restoration enables monitoring. Consent, stability checks, locks and publication rules remain separate.
