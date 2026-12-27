# Desktop verification

Run in a Windows graphical session after [desktop setup](GUI_ARCHITECTURE.md).

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pip_audit --local --vulnerability-service osv
.\.venv\Scripts\python.exe -m datarefine gui
```

## Phase 11 observations

The baseline had 121 passes and two skips. The final suite had 127 passes, zero failures and two skips in 52.09 s. The acquisition and security symlink tests could not create links on this Windows host. Ruff and pip check passed. OSV reported no known vulnerabilities across 144 Python distributions with no skips. No new dependency was needed. This audit does not independently check bundled Chromium or JavaScript. See [distribution notes](GUI_ARCHITECTURE.md#dependencies-and-redistribution).

The native tests use separate processes. They cover chart completion, responsiveness, missing files, duplicate refresh suppression, offline operation, navigation, compact layout, reduced mode and closing during a refresh. Temporary copies exercise changed hashes, invalid counts, incomplete runs, malformed JSON and injected labels even after recalculating checksums. The existing CLI suite ran unchanged.

For visual regression, compare a default window with the collapsed sidebar and an 840 px wide window. Toggle motion, click Gross, resize, refresh and scroll through the supporting panels. Local captures in ignored logs include desktop.png, rail.png, compact.png, support.png, enter.png, draw.png and clicked.png. Loading, missing and invalid captures used a gated worker and isolated temporary report roots. The captures show intermediate KPI values, growing bars, a partial donut, progressive lines and legend filtering. Full keyboard equivalents for chart gestures and cross-platform rendering remain unverified.

## Local timings

One Windows sample used Python 3.14.4 and the existing local database. A monotonic timer began immediately before create_window, after imports and Qt initialization. These are single observations with existing reports. They exclude interpreter startup and pipeline generation.

| Observation | Result |
| --- | ---: |
| Shell construction | 801 ms |
| Initial worker report processing | 22 ms |
| Ready including health check, elapsed | 1.521 s |
| First ECharts completion, elapsed | 3.884 s |
| Chart time after Ready including animation | 2.363 s |
| Refresh through Ready | 72 ms |
| Report work within refresh | 16 ms |
| Sidebar request to final width in a separate probe | 239 ms |
| Sampled process tree working set | 390 MiB |

Busy and rendered signals marked completion. The sidebar probe observed width reaching 68 px. Resizing from desktop to compact reflowed the cards and chart without requiring another report load. The memory sample sums resident sizes of the app and child processes, can count shared pages twice and does not measure peak allocation. No frame-rate guarantee was tested.

The verified snapshot showed 1,067,371 lines, gross £20,047,619.440, net £18,520,578.010, 5,852 eligible buyers, 5,304 codes, 43 country groups, 100.00% retention and 71.66% recovery. The separate signed amount reconciled to £19,287,250.568. Production checks found unchanged workbook, raw CSV and processed hashes and unchanged loaded totals. No pipeline rerun was needed.

The Linux CLI workflow does not install desktop extras. Frozen packaging, redistribution review and the publication inventory remain separate work.

## Phase 12 observations

The complete Windows suite passed 144 tests in 61.93 seconds with zero failures and the same two symlink skips. Ruff and pip check passed. The 17 additions cover invalid controls, bound parameters, date ranges, sorting, pagination boundaries, analyst access, mismatched loads, privacy, CSV size and formula protection, cancellation, empty pages, unavailable queries, stale completion, reduced mode and worker shutdown.

Live checks exercised all ten sorting keys with disjoint adjacent pages and exact reverse navigation. The GUI exported a filtered 50-row page in a temporary directory. A separate controller check declined then accepted replacement of a synthetic CSV. The native file chooser itself was not automated. A simulated worker failure exercised the unavailable state without stopping PostgreSQL.

Ignored local captures use the logs/ex- prefix with default, active, search, details, compact, loading, empty, offline, sort, columns and export PNGs. Intermediate captures include sliding and opening. Compare with the [Explorer measurements](DATASET_EXPLORER.md). All 40 pipeline report hashes matched. The production workbook, raw and processed files, database run ID, 1,067,371 records and signed amount of £19,287,250.568 were preserved.

## Phase 13 observations

The baseline was 144 passes and two skips. The full Windows suite reached 174 passes, zero failures and two skips in 50.72 s. Both skips were unchanged real symlink creation tests in acquisition and security. Ruff, pip check, doctor and status succeeded. The original CLI launcher opened a responsive window and exited normally. Native Qt probes used the same create_window path for controlled navigation and window capture.

The 30 additional tests cover raw versus processed identity, malformed and oversized inputs, counts, percentages, categorical labels, injected content, empty or missing reports, exact repeats, invalid numerical values, quartiles, bin totals, whiskers, temporal and country reconciliation and customer redaction. The native event-loop test checks eight sections, the first eight rendered cards in reduced mode, histogram changes, a single retained chart instance, compact layout, stale delivery rejection, refresh coalescing, missing report recovery and shutdown with an active worker.

### Local measurements

The profiling page was opened after the existing Overview initialized. Timings use a monotonic clock. Report phase medians use 30 warm reads after one warmup. Other figures are individual observations across native sessions. Chart completion uses ECharts finished events relayed through document title changes.

| Operation | Observation |
| --- | ---: |
| Page selection to delivered snapshot | 93 ms |
| File reads, identity and checksum checks | 4.73 ms median |
| Statistical validation | 0.47 ms median |
| Projection construction | 0.17 ms median |
| First swapped frame with a nonzero visible KPI | 101 ms after selection |
| First country chart including entrance animation | 1.49 s after selection |
| Missing values section through chart completion | 885 ms |
| Monthly activity through chart completion | 1.41 s |
| Linear scale click to completion in reduced mode | 86 ms |
| Zoom reset click to completion in reduced mode | 65 ms |
| Refresh to snapshot delivery | 23 ms |
| Resize to first frame at 820 × 680 | 97 ms |

The measurements exclude interpreter startup and raw aggregate generation. The first frame is a rendering proxy. It does not measure full animation duration. Window capture, process scheduling and other activity can affect these figures. A real range drag changed the displayed population to 1,066,375 lines with 996 excluded. Reset restored the full range.

The process tree used about 495 MiB resident after compact rendering. Five successive Overview → Explorer → Profiling cycles sampled about 499, 499, 499, 489 and 488 MiB. There was no sustained increase in this short observation. Summed process working sets include WebEngine and may count shared pages repeatedly. This cannot establish peak memory or rule out longer-term leaks.

Screenshots in ignored logs use the profile- prefix. Overview, matrix, stack, missing, duplicates, qty, price, qtybox, pricebox, columns, description, detail, months, hours, signals, quality, reports, compact, reduced, zoom and reset cover the [dashboard](DATA_PROFILING_DASHBOARD.md). Entrance and reveal show intermediate frames. Loading used a deliberately gated reader and missing-file used an empty temporary root. Neither changed production reports.

All 40 existing pipeline report hashes, the database load identity, transaction count and signed sum, the workbook and both CSV hashes, schema column signature, analyst table grants, migration files, pipeline lock file and license/notice hashes matched before and after. The supplement was regenerated twice with an identical SHA-256. No production pipeline was run.


## Phase 14 observations

Run `python -m pytest tests/gui/test_clean_dashboard.py -q` in the GUI
environment. The Windows baseline was 174 passed and two skipped. The
full suite after implementation passed 201 with zero failures in 77.36 s.
The same two acquisition and security symlink checks skipped because
this host could not create symlinks. Ruff, pip check and doctor passed.
CLI status showed valid caches and a current executive report.

The new tests exercise the historical projection, semantic corruption
after checksum validation, CSV identity, paths, privacy, size limits,
cancellation and replacement. A separate real Qt process drives all
sections, checks frame placement after leaving Operations, reuses the
chart, filters operations, exports selected steps, recovers from missing
reports and closes during a held read.

The standard GUI command opened a responsive Windows window and exited
with code zero. Instrumented launches used the same create_window factory,
native QML and local WebEngine. QQuickWindow captures in ignored
`logs/clean-*.png` include the eleven sections, expansion, waterfall,
report inspection, filtering, export, compact and reduced layouts,
an intermediate counter frame, a worker held for loading visibility and
a temporary missing root. No production artifact was moved. The export
probe supplied a local temporary URL directly. Native chooser interaction
and manual overwrite prompts were not automated.

### Cleaning dashboard performance

Python 3.14.4 and PySide6 6.12.1 on the local Windows checkout. Median
wall times from 30 consecutive reads with warm filesystem caches follow.
The raw validator includes its own I/O and identity checks.

| Component | ms |
| --- | ---: |
| Cleaning, load, analysis and manifest reads | 12.586 |
| SHA-256 comparisons and decoding | 1.731 |
| Raw profile read and validation | 8.495 |
| Audit and financial checks | 1.593 |
| Projection | 0.309 |
| End to end, independently timed | 24.499 |

The following single-run observations use a monotonic clock in the running
app. Navigation starts after the main window loads. Chart completion uses
the renderer's finished signal reflected in the page title. Frame timings
use the next queued frameSwapped callback, an approximation of visual latency.

| Interaction | ms |
| --- | ---: |
| Navigation to snapshot delivery | 68 |
| First nonzero KPI frame from worker release in a separate gated run | 78 |
| Navigation to first completed animated chart | 1,573 |
| Chart switches including animation | 873–1,221 |
| Search / category filter / report inspection to next frame | 27 / 7 / 10 |
| Refresh to snapshot delivery | 111 |
| Resize to 820 × 680 to next frame | 150 |
| 14-step export to completion signal, excluding dialog | 17 |

Summed process-tree resident memory was 576.2 MiB before cycling through
Overview, Dataset Explorer, Data Profiling and Data Cleaning. Samples
after each cycle were 666.9, 667.2, 667.0, 657.3 and 657.2 MiB with
650 ms between destinations and reduced motion. The initial increase
coincided with first visits to the other pages. Later samples showed no
sustained increase. Shared pages can be counted twice and short samples
cannot rule out long-term leaks.

Before and after checks matched workbook, raw and processed hashes, the
database load ID, signed total, transaction count, visible column signature,
analyst table rights, migrations, pipeline lock file, 40 report hashes,
profiling supplement, license and chart notices, launcher and shortcut.
These checks cover the observed schema and privileges, not a full catalog
or role audit. No production pipeline was run.

## Phase 15 observations

The Windows baseline passed 206 tests in 89.16 seconds. With the new
business tests the complete suite passed 225 with zero failures in 92.72
seconds. Both runs skipped the same two real symlink tests in acquisition
and security because the host could not create symbolic links. Ruff,
pip check, pipeline doctor and pipeline status passed. The standard
native GUI launcher opened a responsive DataRefine window and exited
with code zero.

Run `python -m pytest tests/gui/test_business.py -q` in the project
virtual environment. The tests cover aggregate identity, malformed files,
reconciliation, exact values, label rejection, growth, threshold crossings,
cohorts, filtering, rankings, exports and native Qt behavior. The native
test waits for WebEngine completion, checks that the plot object persists,
requests export to a temporary local URL, checks retained results on
failure and closes during an active refresh. The Windows file picker and
overwrite prompt were not driven interactively.

### Snapshot replacement

An isolated copy of the aggregate inputs moved ten synthetic buyer counts
from the second RFM group to the first. It recomputed segment means and
updated the fixture hashes, leaving the buyer and gross totals fixed.
This tests coherent aggregate delivery without creating transaction-level
evidence. The largest segment moved from 1,328 to 1,338. The chart payload,
table and KPI changed in the same app instance. A subsequent missing
directory left the prior snapshot visible with a stale warning. The test
fixture is excluded from analytical findings.

Instrumented native launches used the production window factory. Local
captures under ignored `logs/b15-*.png` include sales, monthly, growth,
bridge, sensitivity, products, ranking, top20, pareto, cancellation,
detail, customers, segment, cohorts, markets, country, share, compact,
reduced, animation, loading, missing, original, updated and stale.
The last two refresh states involving synthetic results are test evidence
only. The missing state used an isolated path.

### Local performance

Python monotonic clock, Windows, Python 3.14.4 and Qt Quick. Median of
12 consecutive reads with warm filesystem caches, with other GUI work
on this host. Each median is independent.

| Provider operation | ms |
| --- | ---: |
| Bounded reads, identity checks, Overview validation and CSV parsing | 221.35 |
| Cross-table semantic validation | 786.86 |
| Snapshot projection | 18.62 |
| Complete validated snapshot | 1,039.91 |
| Net ranking and filtered product page for mug | 16.10 |

Single observed GUI timings from navigation in an already started
application. A queued frame callback approximates first display.
The ECharts finished event updates the document title and includes
animation and local WebEngine startup on the first chart.

| Interaction | ms |
| --- | ---: |
| Sales navigation to snapshot delivery | 966 |
| First nonzero KPI frame | 1,003 |
| First completed animated chart | 3,416 |
| Monthly growth / bridge switches to chart completion | 922 / 950 |
| Product gross to net ranking | 1,005 |
| Product search to next frame including 155 ms debounce | 227 |
| Isolated refresh to delivery / first captured updated chart | 680 / 2,300 |
| Compact resize to next queued frame | 182 |

The updated chart capture time is an upper bound. Measurements describe
these local sessions and do not guarantee a response time on other hosts.
Summed process-tree resident memory was 587.2 MiB before five cycles
through Overview, Explorer, Profiling, Cleaning, Sales, Product, Customer
and Geographical Analytics with reduced motion and 475 ms per route.
Cycle-end samples were 772.2, 777.3, 778.3, 774.0 and 775.1 MiB.
The initial step coincided with initializing additional pages and chart
processes. The subsequent spread was 6.1 MiB with no sustained increase.
Shared memory may be counted more than once. This is not a long soak test.

Before and after checks matched workbook, raw and processed checksums,
database run identity, 1,067,371 transaction lines and £19,287,250.568,
observed schema column signature, analyst table permissions, five migration
files, lock file, 40 report digests, profiling supplement, MIT and chart
license/notice files, executable and desktop shortcut. No production
reports or manifests were regenerated.

## Phase 16 observations

On Windows the first baseline run timed out in the existing Explorer race test. The unchanged test passed separately in 6.56 s. The final suite passed 249 tests in 173.03 s with zero failures and the same two real Windows symlink creation skips in test_acquisition and test_security. Ruff, pip check, doctor, status and dry run passed. Tests cover malformed frames, ordering, lock contention across processes, bounded history, report rollback, simulated staging and cleanup boundaries, actual disposable database rollback, Qt process failure, close deferral, reduced motion, stale responses and grouped refresh.

A dedicated temporary checkout, random Compose identity, separate loopback port, fresh database storage and independent secrets used the verified workbook, raw CSV and basic profile. The initial setup run of the baseline engine took 628.165 s. The native monitor then cancelled during raw validation and stopped before profiling. An altered isolated CSV triggered an acquisition failure. After restoring the private CSV the first monitored success verified 1,067,371 lines, four executed stages, seven cached stages and a newly generated distribution supplement. Engine time was 36.292 s and child wall time was 40.6 s. The next run executed three checks and reused eight stages in 28.314 s engine time and 32.884 s child time. Distribution modification time and SHA-256 were unchanged. Its bytes matched the existing production supplement. These runs are not cold benchmarks.

Measurements used the real Qt window, QProcess and event loop. The monitor object appeared in 150 ms in the first isolated test. Initial status including interpreter startup took 21.05 s. In the repeat test the process was running by 30.79 ms and the first event arrived at 3.797 s. For 91 received events the median difference between child UTC timestamp and GUI delivery was 3.407 ms, maximum 50.943 ms. The next frame after each active stage signal took 5.8–23.1 ms in the warm test. During processing a 50 ms timer delivered 646 callbacks with a 68.1 ms 95th percentile gap. Cancellation request to child exit took 3.33 s during raw validation. Aggregate refresh took about 761 ms after exit, excluding the independent Explorer request and chart animation. A separate synthetic log stress measurement appended 10,000 messages in 17.36 ms, retaining 160, with the next batched frame at 26.2 ms. This measures deque insertion and one render, not 10,000 independent repaints. Screenshot files under ignored logs/m16-*.png show real executions only.

Summed process-tree working set in MiB after five nine-page cycles at 500 ms per page was 811.5, 823.5, 833.2, 842.5 and 852.3. An independent reduced-motion run started at 797.0 after initialization. Twelve Monitor–Overview cycles ended at 794.4. Twelve subsequent full cycles at 380 ms per page reached 905.1 and settled at 899.0 after four seconds. A separate route comparison stayed near 792 on pages 0–4, then reached 849 after five business-only cycles, 898 after five cycles excluding the monitor and 934 after five full cycles. Growth was concentrated in the parent process and persisted after explicit Python and QML collection. Four WebEngine child identities remained stable. The underlying allocation source remains unresolved. Idle monitoring used approximately 3.12% of one logical core across the process tree over four seconds. These are short host-specific samples. Shared memory may be counted multiple times.

Before and after snapshots matched source workbook, raw and processed hashes, database load identity, row count, £19,287,250.568 signed total, schema column signature, analyst table privileges, five migrations, all 40 tracked report hashes, distribution file, lock contents, license and ECharts notices, launcher and desktop shortcut. The temporary Compose service, named volume and workspace were removed after checking ownership. No production run was started. A real mid-commit kill was deliberately avoided. Staging cancellation is covered with a synthetic boundary and separate database rollback tests.

## Phase 16.5 observations

The Windows baseline passed 249 tests. The final suite passed 254 with zero failures in 118.62 seconds. Both runs skipped the two symlink cases in test_acquisition.py and test_security.py because creation permission was unavailable. Ruff, pip check, CLI doctor, status and native smoke checks passed. Dataset Explorer passed six direct repeats with the original deadline. Regression tests exercise out-of-order delivery and cleanup.

The [performance report](GUI_PERFORMANCE_OPTIMIZATION.md) describes the Qt event loop controls, fixture isolation, readiness comparisons and 30-minute soak. Keep benchmark logs local. Compare refresh and navigation separately because their memory trends differ.

## Phase 17 verification

Run `.\.venv\Scripts\python.exe -m pytest -q tests/gui/test_desks.py` for the 22 catalog, security, inventory, export and native lifecycle regressions. The suite uses temporary report copies, an isolated simulated catalog and a cancellable test connection. The changed database identity test updates a fixture reconciliation and manifest, observes the stale interval and rejects the old generation. Real read-only queries were tested separately. No production write or failure injection was performed.

The full suite passed 276 tests in 151.36 seconds. Two host symlink skips remain in test_acquisition.py and test_security.py. Ruff, pip check, doctor and status passed. In a native Windows session all eleven destinations opened. The capture set includes overview, metadata, keys, relationship diagram, rows, SQL, success and sanitized failure, reconciliation, report search, categories, previews, compact and reduced-motion states. Missing and corrupted PDFs used a disposable copy. The existing synthetic RFM redistribution and verifiedRefresh signal exercised publication without running the pipeline. Save tests passed local temporary URLs to the same controller used by the native dialog. Manual interaction with Windows overwrite prompts remains unverified.

See [performance and reproduction](GUI_PERFORMANCE_OPTIMIZATION.md). Raw captures and timing logs are local and Git ignored.

## Phase 18 synchronization evidence

Run the full suite with `.\.venv\Scripts\python.exe -m pytest -q -rs`. The final Windows run passed 310 tests in 137.07 seconds with no failures. Two symlink-creation checks in test_acquisition.py and test_security.py skipped because this host denies symlink creation. Ruff, pip check, CLI doctor and status passed. The 34 tests in tests/test_sync.py include a real Windows byte lock, Qt watcher lifecycle and replacement reconciliation, coalescing, journal interruption, cleanup ownership, classification and simulated model delivery.

Synthetic comparisons included duplicate, cancellation, multiple append, extreme quantity, missing description, price, quantity and description changes, reordering and disjoint replacement. They check conservative planning. They do not prove a specific quartile shift or recovery-rule change in PostgreSQL. Synthetic failure injections check preservation of the active pointer. Actual PostgreSQL tests used disposable projects, including advisory exclusion and rollback. The complete desktop scenario, timings, chart update and recovery boundaries are in [the demonstration](REAL_TIME_SYNCHRONIZATION.md) and [recovery notes](SYNCHRONIZATION_RECOVERY.md).

Native captures under ignored logs cover the eleven working pages, stable-file wait, pending changes, publication, invalid schema, restored data, cancellation, compact and reduced-motion views. The growth acknowledgement frame was captured during KPI animation. A reopened verified view confirmed the settled values with monitoring disabled. A final fresh 26,684-row native run published £508,143.510, reverified the unchanged source and retired its isolated resources. Production preservation checks matched workbook, CSVs, database run and totals, schema column signature, analyst table privileges, migrations, 40 report digests, supplement, lock, license, notices, launcher and desktop shortcut.

## Phase 19 generic dataset verification

The baseline run had 309 passes, two Windows symlink skips and a failure in test_latest_explorer_order. Its isolated rerun passed and the unchanged test passed in the final full suite. With Docker Desktop running and the postgres:17.12-bookworm image present, use the following PowerShell commands to include the disposable PostgreSQL test.

```powershell
$env:DATAREFINE_TEST_TABLES = '1'
.\.venv\Scripts\python.exe -m pytest -q -rs
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pip check
```

The measured full run passed 353 tests with 0 failures in 177.21 seconds. Two host restrictions on symlink creation skipped tests in test_acquisition.py and test_security.py. Without opt-in the isolated integration test also skips. Ruff and pip check passed. Fixtures cover strict CSV parsing, spreadsheet rejection, mixed schemas, ordinal identifiers, exact amounts, missing values, repeats, time series, protected fields, chart compatibility, IQR, interrupted publication, cancellation and drift. The separate large synthetic trial used 100,000 rows. No generic tests require the production database for storage.

The native Windows demonstration used Qt events and controller actions in a running desktop application. It injected a local file drop, changed Region from inferred Category to Text with the Category role, trimmed 15 values, protected Contact, assigned EUR and additive use to Amount, and removed one exact repeat. It preserved 60 of 61 rows with two missing observations, opened a second 18-row worksheet, returned to retail, and exercised 50 generic switches. Six watched saves produced 65 to 70 retained rows and six changed chart acknowledgements. Changing a header preserved the last verified generation. The harness drove the native application programmatically. It did not exercise the Windows file chooser manually. Native captures and timings stay under ignored logs. See [benchmarks](GUI_PERFORMANCE_OPTIMIZATION.md).

The [workbook recovery checks](WORKBOOK_RECOVERY.md) added three acquisition regressions after the first Phase 19 suite. The final full suite passed 356 tests with the same two environmental skips. The final desktop smoke check also exercised reopening, a watched edit, renaming, archiving and confirmed removal while preserving the original input.


## Phase 20 desktop settings and health

The Windows suite with DATAREFINE_TEST_TABLES=1 passed 379 tests in 149.51 seconds. Two existing file-link tests skipped because Windows denied symlink creation. The initial new GUI test accessed the chart before loading finished. It now waits for actual rendering with a bounded Qt event loop. No Dataset Explorer concurrency failure recurred.

Local evidence under ignored logs/evidence20 includes all thirteen routes, settings topics, focus, restart, defaults, monitoring, JSON preview, database failure using a closed port, and a synthetic same-size workbook checksum mismatch. A temporary native export matched the preview bytes. A separate process read the saved version 2 profile, restored Settings, Light, Reduced and 120%, then confirmed defaults. A disposable CSV and isolated PostgreSQL database exercised switching and retirement. Source and active and previous files matched before and after confirmed cleanup.

Observed Windows scaling was 125%. Native window sizes included 1366 × 768 and 720 × 540. Additional runs used Qt scale overrides for 1920 × 1080 and 1440 × 900. These verify logical layouts on one desktop. Tab, Shift+Tab, Ctrl+F, Ctrl+O, Ctrl+comma, F1 and arrow selection were exercised. Exhaustive modal traversal, external system theme changes and Narrator were not verified. See [timings](GUI_PERFORMANCE_OPTIMIZATION.md).

## Phase 21 native QA

Use an interactive Windows session with an active test window for shortcut tests. The initial Ctrl+comma test failed while other windows were running. The test now waits for actual activation before sending keys. The Explorer ordering test had one failure in 30 runs before serializing completion on the GUI thread and zero in 30 afterwards. This sample cannot exclude rare scheduling faults.

Review [keyboard and native dialog results](ACCESSIBILITY_VERIFICATION.md), [performance](PERFORMANCE_BENCHMARKS.md) and [stability](MEMORY_STABILITY.md). The local gallery in logs/qa21/index.html contains real Windows captures and trend plots. Keep it private. The [test matrix](TESTING.md) distinguishes subprocess coverage from standalone native tests.
