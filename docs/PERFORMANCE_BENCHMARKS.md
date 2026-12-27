# Phase 21 performance benchmarks

Measured on 21 December 2026 on Windows 11 AMD64 with 12 logical processors, 15.64 GiB physical memory, Python 3.14.4, PySide6 6.12.1 and PostgreSQL 17.12 on local Docker. The desktop and background work overlapped. Windows file caching, antivirus, GPU scheduling and Docker resources were uncontrolled. Single runs describe this machine. Local measurements reside in logs/qa21. Historical phase reports are unchanged.

## Retail processing

A disposable project, separate volume and local verified workbook copy completed in **860.751 seconds** including workspace preparation. The supported cold workflow met the 1,800-second target. The pipeline itself took 853.045 seconds. A subsequent reuse pass took 25.653 seconds. Total harness time including reuse was 888.121 seconds. Dependencies and the database image were present. No network dataset or image download was timed. The earlier interrupted run included a host suspension and is excluded from timing comparisons.

| Cold stage | Seconds |
| --- | ---: |
| Environment | 2.003 |
| Acquisition including Excel conversion | 250.733 |
| Raw validation | 2.868 |
| Profiling | 79.335 |
| Cleaning | 169.982 |
| Independent audit | 118.199 |
| Database setup | 13.154 |
| Database load | 170.782 |
| Eight analyses | 29.844 |
| Three visualizations | 8.872 |
| Final verification | 7.165 |

The isolated run reconciled 1,067,371 processed and loaded rows, passed financial checks and confirmed cleanup. The copy operation and database used their own storage. The production pipeline was never invoked.

## Generic import

Each case ran once in a fresh Python process with generated numeric CSV values. All reopened row counts matched. Durations in seconds include database provisioning where applicable. Inference is part of preview. Review includes profiling, cleaning, auditing and additional validation. Chart time measures histogram preparation. A Windows peak working set includes interpreter startup and excludes Docker. Disk is the temporary tree including the input and snapshot at reopen. Database size is a separate logical snapshot. These storage figures do not capture transient peaks.

| Rows × columns | Preview | Infer | Review | Profile | Clean | Audit | DB | Reports | Chart | Reopen | Peak MiB | Disk MB | DB MB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 × 5 | .202 | .007 | .113 | .009 | .001 | .100 | 6.651 | .165 | <.001 | .878 | 105.6 | .018 | 7.77 |
| 10,000 × 5 | .251 | .009 | 1.229 | .814 | .049 | .123 | 7.082 | .246 | .025 | 1.155 | 120.2 | .94 | 8.62 |
| 100,000 × 5 | .266 | .024 | 11.146 | 7.549 | .283 | 1.397 | 10.882 | .422 | .288 | 3.240 | 278.6 | 9.49 | 16.06 |
| 199,999 × 5 | .236 | .011 | 23.957 | 15.777 | .990 | 2.547 | 16.294 | .450 | .642 | 5.419 | 455.7 | 19.19 | 24.34 |
| 14,999 × 80 | .415 | .132 | 22.861 | 17.652 | .419 | 1.211 | 12.227 | .458 | .027 | 3.925 | 403.5 | 17.94 | 14.90 |

A separate 100,000-row review consumed 6.00 process CPU seconds over 6.268 wall seconds. This spread illustrates host variability. Text-heavy data can cost more. Retain the simultaneous limits of 32 MiB, 200,000 records, 80 columns and 1.2 million cells. The oversized sparse test rejected one byte above the file limit. Low space was injected through the disk usage probe. No drive was filled.

## PostgreSQL and storage

The first read-only EXPLAIN ANALYZE series measured first page 1.591 ms, France filter 14.125 ms and gift search 25.512 ms using index scans within the limited plans. Signed amount sorting cost 563.4 ms with a hash join, sequential scans, sorting and gather merge. A parallel whole-table count and sum took 121.209 ms. Twelve analyst connection plus SELECT 1 probes ranged from 13.98 to 40.81 ms with median 22.17 ms. A repeat series in security.json may differ due to caching. The isolated generic lineage seek used an index scan at all five sizes. Preserve keyset pagination. Sorting is the main measured query cost. Quantify sort frequency, additional index storage and load penalties on a copy before considering a migration.

The original workbook occupied 45,622,278 bytes, raw CSV 93,181,428, processed CSV 324,251,518 and report tree 3,762,638. PostgreSQL reported 537,589,427 bytes for the database and 529,547,264 bytes for application schema tables including indexes. The separate cold workspace occupied 469,011,219 bytes. Database sizes omit some engine overhead such as WAL. Keep space for the source, active, previous and candidate snapshots, concurrent scratch files, logs, backups and Docker storage. Never delete an unverified generation to free space.

## Native desktop startup and idle load

Three independent fresh application processes with temporary settings reused the OS cache. Monotonic timing starts before imports and excludes interpreter launch. The window returned in 2.848–3.647 seconds, median 3.247. Overview payload availability took 3.492–4.308 seconds, median 3.933. The rendered signal took 5.329–6.256 seconds, median 5.947. Payload readiness alone cannot establish first paint. No reboot or cold OS cache test was performed. The earlier instrumented startup including small fixture setup took 3.977 / 4.745 / 7.187 seconds and the repeat soak took 5.996 / 7.174 / 9.644. These runs differ in background activity.

Across 60 resizes between 900 × 625 and 1250 × 730, the median time to a window readback was 58.67 ms and p95 99.90 ms including a 15 ms event-loop yield. One ECharts zoom command plus two browser animation frames took 27.30 ms. These are proxies for responsiveness. The native close to event loop return took 25.85–45.16 ms with median 38.41 ms. It excludes final process teardown.

Parent CPU is normalized to one logical core. During initial dashboard preparation through animation settling it ranged from 78.5 to 89.4%. After an additional three seconds of settling, 15-second Overview intervals ranged from 0.21 to 0.52%, median 0.31%. The shorter eight-second observations after one second on Overview, Health and Settings respectively measured 15.8%, 4.3% and 1.6%. Allow animation and startup work to finish before diagnosing idle polling. Two of three shutdown CPU readings rounded to zero and one measured 59.9%. These intervals are too short for reliable shutdown CPU comparisons. Child renderer CPU and GPU use are outside this parent series.

## Extended desktop observations

| Operation | Samples | Median ms | p95 ms |
| --- | ---: | ---: | ---: |
| Navigation property change | 1,378 | 12.63 | 136.12 |
| Combined filter and sort to loading cleared | 106 | 318.85 | 703.24 |
| Theme, scale and contrast dispatch | 106 | 157.03 | 309.62 |
| Verified report preview | 35 | 126.19 | 210.04 |
| System Health inspection | 106 | 1,499 | 2,572 |
| Open generic table including first import | 27 | 2,432 | 3,358 |

Dispatch timings cover synchronous QML work, excluding subsequent frame completion. The slowest style dispatch took 484 ms. Treat binding churn during combined updates as a responsiveness concern. The switch harness waits an extra 300 ms after each request. Initial import cost dominated the 8.51-second maximum. Separate short 26-action runs had dispatch p95 of 295.43 ms before and 167.23 ms after. Host load differed and median dispatch increased from 5.86 to 6.25 ms. No causal speedup is established.

Parent interval CPU medians on Overview, Explorer, Sales Analytics, Health and Settings were 8.8%, 27.6%, 35.3%, 32.65% and 29.7%. Switch plus watch setup measured 35.8% and replacement through publication 31.3%. Work overlaps these intervals. The [stability study](MEMORY_STABILITY.md) documents the interruption.

## Million-row watched copy

The Windows app used a dedicated monitored copy and generation-specific PostgreSQL and reports. Initial publication reached Updated 980.189 s after the observation clock started. The rendered Overview and matching Explorer, report and catalog identities were checked after another 2.45 s including a 1.25 s settling delay. This first generation contained 1,067,371 lines totaling £19,287,250.568. Its directory was 469,029,098 bytes in addition to the 93,181,428-byte monitored CSV.

An isolated synthetic append at 991.417 s triggered detection at 991.443 s, about 26 ms later. The app selected a full refresh at 1,048.773 s. Cancellation was requested during cleaning at 1,281.375 s and completed at 1,380.369 s. The harness expected Updated and failed that assertion. **Post-edit database reconciliation, publication, chart update and total successful refresh latency remain unverified.** The edit was never applied to production. WebEngine recorded a graphics context loss. Its role in the interruption is unknown. The disposable home was gone at follow-up and Docker showed only the healthy production DataRefine container.

A partial series of 78 observations over 1,161.87 seconds sampled roughly every 15 seconds starting during the first refresh. The working folder including the previous generation, input, scratch and candidate files peaked at a sampled 1,140,308,564 bytes. Process-tree working set peaked at 1,236,082,688 bytes and private memory at 2,107,105,280 bytes across up to nine processes. Interval CPU for surviving processes had median 93.66% and p95 106.02% of one core. Short-lived processes, database VM overhead and between-sample peaks are missing. Budget several GiB of free space across the workspace and Docker storage and confirm capacity before creating another generation.

## Future regression review

Compare at least three matched trials on equivalent hardware, data and workload. Investigate repeated median or p95 increases over 25% relative to the local startup, navigation, preview, switch and diagnostic baselines, allowing at least 20 ms for short UI actions. Collect repeated chart zoom and watcher detection observations before gating on those single samples. Investigate consistent delays above twice those observations. Preserve the 30-minute cold target. A successful edited million-row publication needs a first complete baseline. Investigate settled Overview CPU above 1% of a core across three comparable 15-second samples, counts that fail to return to baseline, or continued growth beyond the observed memory envelope over repeated full hours. These are proposed review triggers. Do not make ordinary tests depend on wall time.
