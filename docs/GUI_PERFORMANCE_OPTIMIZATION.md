# GUI memory and stability investigation

Phase 16.5 covers the nine functional routes, report refresh and the cost of a read-only monitor inspection on Windows. Measurements use the existing Python 3.14 environment, Qt Quick and WebEngine. Local test evidence belongs in the ignored logs directory.

## Reproduce

Use an interactive Windows session with the development and GUI test extras, the existing verified aggregate reports and a healthy local database. The developer environment already includes psutil. Run from the project root.

```powershell
.\.venv\Scripts\python.exe scripts/profile_gui.py --background
```

The optional flag positions a shown native tool window off the visible desktop to avoid accidental interaction. Omit it for a visible benchmark. Keep the PC awake, leave the benchmark window open and avoid other processing jobs. Allow at least 30 minutes after initialization. The program prints a unique CSV filename and exits zero only after completing the workload and checking shutdown. To graph that file, supply just its printed filename to `scripts/plot_gui_memory.py` using the same interpreter. The graph is written beside its CSV. The plotter rejects incomplete sessions and does not overwrite existing files.

The test drives the actual event loop with one single-shot timer. It visits all routes and waits for outstanding work and the read-only monitor check. Three full warm-up cycles precede the measurement window. It samples idle state, switches between an inert placeholder and each individual destination five times, then runs 100 business cycles and 50 full cycles. Dwell times are 350, 420 and 410 ms respectively. Later segments cover normal animations, chart changes, table searches and sorting, 20 unchanged refreshes and 100 changed generations. Remaining time is filled with nine-page cycles. A final quiet interval precedes shutdown.

The two disposable report fixtures reuse the business test suite's aggregate-only copy and synthetic redistribution between two RFM segments. The changed fixture recalculates affected averages and identities. The benchmark checks exactly one response per request, verifies whether the analysis identity changed and uses weak references to count surviving generations. No production report or database record is changed. The application loads reports asynchronously and Explorer uses the existing restricted analyst query. Pipeline Monitor runs an inspection only.

## Why the earlier benchmark grew

A controlled reproduction changed only event delivery in a diagnostic driver. It selected the four business routes repeatedly with a 180 ms dwell and called `processEvents()` in a loop with a short sleep, outside `app.exec()`. One representative table row per cycle had its destroyed signal counted. During eight cycles on the original table, parent working set rose from 422.8 to 513.8 MiB. No tracked old rows were destroyed. Traced Python allocations moved from 3.56 to 3.61 MiB. An explicit diagnostic dispatch of Qt DeferredDelete events destroyed all eight tracked rows and reduced working set to 491.4 MiB. Eight more cycles with deferred delivery ended at 478.5 MiB. This explains why Python and QML collection alone failed to fix the earlier harness.

The original application already ran a normal Qt loop. In a separate 15-cycle control using `app.exec()` and a 220 ms timer, all 15 monitored obsolete rows were destroyed. The high growth rate seen with manual event pumping did not persist. These measurements support a deferred-deletion backlog in the old measurement procedure and unnecessary delegate churn in the table. They do not establish a general Qt leak or assign every retained native byte to a particular allocator.

| Matched business-only test | Original | Optimized |
| --- | ---: | ---: |
| Parent working set after 8 manually pumped cycles | 513.8 MiB | 414.6 MiB |
| Working set at normal-loop cycle 5 | 444.1 MiB | 404.4 MiB |
| Working set at normal-loop cycle 15 | 446.6 MiB | 405.1 MiB |
| Parent private memory at cycle 15 | 827.0 MiB | 779.2 MiB |
| Median synchronous route change | 65.125 ms | 21.85 ms |

The two-page controls initialized Overview and the shared business view. Their absolute footprints are not directly comparable with the nine-page soak. Process startup, graphics resources and concurrent activity vary between sessions. The optimized manual-loop control retained the same first row by design and checked its identity at each cycle. No production code calls garbage collection or manually flushes Qt events.

## Changes and trust boundaries

BusinessTable keeps one bounded pool of 25 rows with a column capacity derived from the approved table definitions. It hides unused delegates and clears their value bindings. A route change rebinds cells rather than rebuilding a nested Repeater for every cell. The controller keeps at most four default first-page projections and matching export selections. Arbitrary searches, nondefault metrics and pagination do not add cache entries. A validated replacement clears the cache. A rejected refresh retains the prior snapshot and prevents stale exports, including cache hits.

The loader, queued token checks, one shared business chart, local-only URL fragment transport, ECharts event registration and existing KPI animations remain in place. No WebChannel bridge is used. Chart finish notifications in a separate visible animated run arrived at 2,183 ms on first Sales navigation, 902 ms for growth and 899 ms for the bridge. Median delivery of five ordinary unchanged refreshes was 439 ms and median time to the corresponding chart finish was 1,321 ms. These include event polling. The earlier Phase 15 observations were 3,416 ms, 922 ms and 950 ms for first render, growth and bridge respectively. These are separate host observations.

## Readiness and Explorer

The original diagnostic status run took 23.456 s including 6.004 s for Python imports. Doctor took 4.293 s. Its PostgreSQL setup validation took 2.534 s and the plan repeated that check in 2.843 s. Cleaning and audit eligibility took 2.629 and 2.919 s. These nested intervals overlap. Repeated checksum reads, Docker checks and imports were significant costs.

The structured status and dry-run commands now share successful database setup evidence for identical settings inside one locked request. The digest map belongs to that request only. At exit every digest in the map is independently rehashed before any success is reported. Errors abort the result. Doctor alone, processing, and subsequent requests perform fresh checks. The monitor labels the last completed inspection with its UTC time. Visualization imports are deferred until analysis validation, avoiding the plotting stack at GUI and doctor startup when unnecessary.

Three interleaved read-only status pairs with identical check outcomes compared independent checks to shared evidence in fresh subprocesses. Median wall time fell from 16.872 s to 8.633 s. Individual independent times were 16.872, 14.945 and 17.206 s. Shared times were 8.484, 8.633 and 10.214 s. The independent control disabled only evidence reuse in the diagnostic process. Both paths used the same updated imports and all integrity checks.

The pre-existing Explorer race test exercised a stale worker, newer replies and shutdown. Its original 40-second limit covers imports, Qt startup, synchronization and teardown. It passed six unchanged isolated repetitions in 5.449–6.405 s and passed both complete suites. The earlier timeout was not reproduced. Host contention is plausible but unproven. A separate barrier-based test now forces reverse completion with multiple invalidations and checks that only the newest response reaches the GUI and that both pools drain. No timeout was increased.

## Reading the evidence

All process counters use bytes in the CSV. MiB means 1,048,576 bytes. Parent working set measures resident pages. Windows private memory measures private committed bytes, which can exceed resident memory. The summed working set can count shared pages multiple times. Child counts cover descendants of the GUI process at sample time. The monitor subprocess finishes before the measured workload.

Python tracing starts after initial warm-up. It omits prior allocations and native Qt, graphics, browser and driver memory. The object counter uses the window's QObject descendant tree, which excludes some visually parented delegates. Model counts combine GC-visible Business instances and weak references. Plot counts and identity checks observe the named Qt WebEngine views. The local renderer reuses one ECharts instance per chart document. No Chromium heap or GPU allocator instrumentation was installed. Worker counts are point samples after actions. A zero count there does not imply no work occurred. Synchronous dispatch, report delivery and final rendering are timed separately.


## Measured workload

The completed-cycle samples below use the background native window. For individual page isolation, each cycle first visits an inert placeholder then the named destination. A row is five cycles long. Parent numbers are working sets in MiB. Timing is the median of per-cycle synchronous dispatch medians, including the placeholder switch. It excludes asynchronous painting and animation.

| Destination | First | Fifth | Dispatch ms |
| --- | ---: | ---: | ---: |
| Overview | 437.74 | 437.79 | 4.74 |
| Dataset Explorer | 437.74 | 437.61 | 1.85 |
| Data Profiling | 437.61 | 438.57 | 2.77 |
| Data Cleaning | 438.58 | 438.57 | 2.99 |
| Pipeline Monitor | 438.66 | 440.27 | 2.76 |
| Sales | 440.38 | 440.29 | 6.50 |
| Products | 440.28 | 440.20 | 5.88 |
| Customers | 440.21 | 440.21 | 5.06 |
| Geography | 440.21 | 441.18 | 5.82 |

| Segment | Count | Parent working set, first → last | Parent private, first → last | Tree working set, first → last |
| --- | ---: | ---: | ---: | ---: |
| Idle samples | 7 | 437.98 → 437.69 | 891.69 → 891.19 | 792.12 → 784.51 |
| Business cycles | 100 | 441.35 → 448.11 | 895.64 → 905.50 | 790.07 → 852.21 |
| Full cycles | 50 | 447.68 → 442.04 | 905.39 → 907.08 | 851.94 → 843.01 |
| Animated cycles | 12 | 443.10 → 445.41 | 910.72 → 914.12 | 859.61 → 856.04 |
| Chart switches | 30 | 445.42 → 446.75 | 914.12 → 916.59 | 855.55 → 855.93 |
| Filter and sort changes | 60 | 446.76 → 447.07 | 916.59 → 918.21 | 856.18 → 855.96 |
| Same identity refresh | 20 | 466.79 → 480.35 | 938.92 → 968.18 | 875.84 → 892.79 |
| Changed identity refresh | 100 | 480.36 → 492.87 | 968.18 → 984.51 | 892.82 → 905.98 |

The 100 business cycles increased parent working set by 6.76 MiB. Most of the increase in the summed working set was in the children. The following 50 full cycles ended below their starting working set. The visible run also completed 100 business cycles, going from 436.79 to 448.54 MiB in the parent. That session closed after 23 full cycles. An earlier start with a multi-hour scheduling gap was also excluded. Neither interrupted run contributes to the timed soak.

With allocation tracing enabled, median refresh delivery was 2,583 ms unchanged and 2,714 ms changed. Tracing began after the original model existed, so a newly tracked replacement contributes to the increase in traced memory from 1.41 to 4.91 MiB at the first refresh. From the first changed refresh to the hundredth, traced allocations moved from 4.94 to 4.96 MiB. Exactly one response arrived for each request. At sample times, one Business instance remained reachable. The test did not force Python or QML collections.

### Additional refresh control

A separate native background session kept only Overview and Customer Analytics initialized. With reduced motion and tracemalloc disabled, it alternated between the same two isolated fixtures for 360 changes. Each cycle waited for delivery, checked a different analysis identity and the same chart view, then allowed 220 ms before measuring. Median delivery was 489.95 ms. The parent working set went from 392.93 to 402.20 MiB and its private memory from 755.68 to 764.88 MiB. Child working sets rose from 149.70 to 181.04 MiB. The last 60 refreshes added 0.57 MiB parent working set and 1.45 MiB child working set. One live model and zero active analytics workers were observed after each delivery. Shutdown passed. Small native increments remain visible, so this test does not establish a hard long-term memory bound. Tracing overhead, different route populations and host load limit direct timing comparisons.

## Extended stability result

The uninterrupted Windows run lasted 1,809.758 seconds after warm-up and shut down cleanly. Of 616 samples, 611 fell between warm-up and shutdown. The maximum sample gap was 5.81 seconds. The native window ran outside the visible desktop during the timed run. Separate visible trials checked rendering.

After refresh testing, another 140 nine-route cycles with reduced motion took a median 7.54 ms per synchronous route dispatch. This excludes asynchronous rendering. Parent working set stayed between 491.223 and 491.656 MiB, starting at 491.56 and ending at 491.60. Parent private memory went from 985.43 to 985.24 MiB, summed working set from 911.83 to 902.79 MiB and traced Python memory stayed at 5.03 MiB. The final seven idle readings settled at 491.44 MiB parent working set, 985.07 MiB parent private, 411.19 MiB child working set and 191.02 MiB child private. Summed working set of 902.63 MiB can double-count shared pages.

Across all samples the window had 1,037 discoverable Qt descendants, four stable WebEngine views and the same four child processes. One business model remained visible to tracking. No active tasks or profile workers remained at sampling boundaries. Parent thread counts varied from 91 to 104 without sustained growth. The higher post-refresh baseline persisted. The final navigation plateau does not establish leak freedom or identify a particular native allocator.

The full suite passed 254 tests with two Windows symlink skips. Before and after checks matched for source and processed hashes, 40 report hashes, profiling supplement, migrations, schema column signature, analyst grants, locks, license and notices. The same PostgreSQL load retained 1,067,371 rows and £19,287,250.568 signed with a £0.000 difference. Changed snapshots used isolated fixtures. No production pipeline run was needed.

## Phase 17 observations

The Windows native benchmark created the standard application window through create_window, used the Qt event loop and captured grabWindow PNGs under ignored logs. It made no production writes. Tables, SQL, previews and exports used real analyst queries and reports. Failure states and the changed generation used a temporary report tree. Timings below come from the 28-cycle run. They are single observations on this host. The worker times include connection setup or report checks. UI delivery uses a 25 ms poll. Layout observations include a scheduled 110 ms settling interval, and preview captures include a 250 ms delay. These are observed intervals, not GPU frame durations.

| Operation | Observed ms |
| --- | ---: |
| Database route synchronous initialization | 11.51 |
| Metadata worker / from navigation to delivery | 140 / 174.71 |
| Table detail / indexes / constraints with layout delay | 135.93 / 121.33 / 122.66 |
| Schema with layout delay | 144.31 |
| Transaction first page worker / including layout | 48 / 183.64 |
| Literal transaction filter worker / delivery | 38 / 61.22 |
| Monthly SQL worker / delivery | 2132 / 2167.47 |
| Product query cancellation to delivery | 33.93 |
| Inventory validation worker / delivery | 611 / 631.52 |
| PDF / monthly CSV / PNG preview workers | 252 / 26 / 271 |
| PDF / monthly CSV / PNG with preview delay | 523.22 / 297.71 / 527.16 |
| PDF / CSV / PNG / Markdown / JSON export | 314.45 / 54.96 / 272.85 / 34.60 / 35.63 |
| Verified refresh signal to both deliveries | 604.46 |
| Resize to 740 × 560 with layout delay | 108.09 |

### Navigation and memory

Drive pages 0–10 with reduced motion at 170 ms dwell, allowing an extra 13 seconds for initialization after the first cycle. Sample psutil memory_info for the parent and recursive children after each cycle. Count page models, named chart views, active worker pools and descendants at sample boundaries. After 28 cycles alternate Database Explorer and Reports 100 times at 100 ms per route. A second trial used three full cycles then 500 pairs at 65 ms per route, sampled every 25 pairs and again after three seconds idle. The longer trial overlapped regression testing. No forced garbage collection was used.

| Sample | Parent working set MiB | Parent private MiB | Child working set MiB | Child private MiB | Summed working set MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| First full cycle | 452.20 | 892.89 | 335.20 | 115.23 | 787.39 |
| Cycle 28 | 466.46 | 956.62 | 354.86 | 122.37 | 821.32 |
| Further 100 pairs | 474.22 | 964.61 | 348.96 | 114.87 | 823.18 |
| Second trial after three cycles | 459.20 | 939.03 | 354.44 | 123.61 | 813.64 |
| After 500 pairs and idle | 461.67 | 941.63 | 343.43 | 109.95 | 805.10 |

The first 100-pair rise prompted the second trial. Parent samples repeatedly rose toward 468 MiB and fell back near 460 MiB, ending 2.47 MiB above the warmed starting value. No continuing linear increase appeared in that interval. There were two initialized desk models, 1,277 discoverable Qt descendants, four named WebEngine views and zero active sampled query/report workers at the navigation boundaries. Child working sets may double count shared memory. Phase 16.5 ended its longer traced soak at 491.44 MiB parent and 902.63 MiB summed working set. Different tracing, workload, page population and duration prevent attributing the difference to the new pages. Neither trial establishes a universal leak bound.

### Reproduction details

Use the native GUI with verified reports and PostgreSQL running. Start on page 9, inspect transaction_items, filter on 85123, execute the monthly query, then cancel product performance roughly 320 ms after submission. Load Reports and open executive PDF, monthly CSV, monthly PNG, executive Markdown and cleaning summary JSON. Export each to a fresh temporary location. Copy the report tree before simulating missing or corrupted files. Restore the copy, apply second_generation from tests/gui/test_business.py to that copy only, then request verifiedRefresh. Verify the changed inventory digest and matching RFM preview. Restore the production reader before the route loops. The local drivers, samples and captures stay under logs.

## Isolated retail synchronization

The 520.365 s Windows demo included 65 circuits of eleven routes with 220 ms requested dwell. First to last sampled MiB were parent RSS 452.39 to 439.71, parent private 970.52 to 873.91, child RSS 365.80 to 363.91, child private 133.26 to 130.23 and summed RSS 818.19 to 803.63. Summed RSS ranged from 799.29 to 821.03 MiB and can double-count shared pages. All circuit-end samples found four named chart views, one file watch, one directory watch and zero active jobs in the eight sampled pools. The ten-second parent CPU sample was 1.6%. Samples exclude Docker, transient pipeline peaks and idle thread counts. They do not establish absence of leaks. See the [synchronization guide](REAL_TIME_SYNCHRONIZATION.md).

## Generic tables in Phase 19

### Windows measurements

The following isolated synthetic trials had six columns. The preview includes stable capture, workbook-independent CSV parsing and type inference. The database interval includes service provisioning, bulk insertion and readback. The report interval covers chart preparation, JSON writing and hashing up to manifest assembly. Reopen verifies files and database. Peak memory is the cumulative Windows process peak working set in the benchmark process. It excludes Docker.

| Measurement | 100 rows | 100,000 rows |
| --- | ---: | ---: |
| Preview | 198.5 ms | 268.6 ms |
| Inference | 11.3 ms | 18.2 ms |
| Profile | 2.6 ms | 1.683 s |
| Policy processing | 0.5 ms | 0.238 s |
| Audit | 1.0 ms | 0.588 s |
| Full review including read | 7.3 ms | 3.101 s |
| Database | 3.336 s | 6.874 s |
| Report preparation | 103 ms | 215 ms |
| Histogram calculation | 0.26 ms | 208 ms |
| Reopen | 687 ms | 1.650 s |
| Folder bytes | 19,767 | 12,480,091 |
| Peak working set bytes | 111,075,328 | 268,439,552 |

A native synthetic workbook with two sheets took 239 ms to inspect and 177 ms to preview the selected sheet, including capture. Across 50 alternating switches the worker took 0.847–1.720 s, median 1.381 s. Windows summed process-tree RSS ranged from 702.13 to 707.99 MiB, starting at 703.60 and ending at 706.95. The earlier 24-switch run rose from 678.99 to 692.86 MiB. We retained the generic chart surface through switches and repeated the test. Across six automatic edits RSS rose from 707.27 to 714.54 MiB. One file watcher and zero active worker jobs were observed at each completed update. More prolonged testing would be needed to rule out slow resource growth. Summed RSS may count shared pages more than once.

Changes were detected 6–10 ms after the synthetic writer started. Completed model publication took 5.167–7.178 s from the write. Observations including polling and a 750 ms settling allowance took 5.936–7.984 s. The regression suite overlapped part of the run. The synthetic benchmark is not a guarantee for wide tables or a complete measurement of peak Docker, temporary or WAL storage. Measurements preceded final audit detail and database startup refinements.


## Phase 20 desktop settings and health

The native harness used monotonic wall time. First settings and health route dispatch took 286 and 153 ms. Changing to Light and 120% took 72 and 60 ms through preference saving and synchronous handlers. These measurements exclude final screen composition. Median file load and save measurements were 1.24 and 12.85 ms over 12 repetitions. A separate light transition took 93 ms through two browser animation frames and title polling. The same chart retained all series data, the 20–80% zoom range and the hidden Net series.

Quick inspection took 1.381 s, detailed inspection 12.810 s, with 35.74 and 34.85 ms inside the fixed file inventory. A 12-call burst with the page visible gave 21.72 ms median per resource sample including Qt notification and 11.90 ms per JSON preview. Default sampling is every three seconds, around 0.72% of the interval in this burst comparison. This ratio is not measured CPU utilization.

Six circuits of 13 routes with 1.25 s requested dwell, repeated inspections, theme and size changes took 115.88 s. Median synchronous navigation cost was 6.95 ms and maximum 175.76 ms. End-of-circuit parent plus descendant working sets in MiB were 825.71, 810.96, 814.93, 813.48, 833.82 and 844.84. Four chart views were found on each Health visit. Parent private memory rose from 907.38 to 1056.05 MiB. Allocator caching and retained allocations were not separated. The short run cannot establish a plateau or leak freedom. Monitor private memory over longer sessions.

## Phase 21 follow-up

System Health separates periodic measurements from changes to the check list. A fresh sample no longer asks QML to recreate the list of unchanged diagnostics. Health history still caps at 60 entries. The Explorer now serializes completion on the GUI thread. These changes have different purposes. No leak repair is inferred from a shorter signal path. See [stability measurements](MEMORY_STABILITY.md) and [timing definitions](PERFORMANCE_BENCHMARKS.md) for the repeat trials.
