# Windows native stability study

## Question and evidence boundaries

Phase 20 recorded a summed working set of 825.71 to 844.84 MiB and parent private memory of 907.38 to 1,056.05 MiB during 78 navigations over 115.88 s. That short interval includes first-use costs. The goal here was to distinguish initialization, retained state and ongoing allocation. The new study used the real application with temporary preferences, existing retail read access and disposable generic sources. It never activated production monitoring.

The observer recorded counters after actions, without retaining a list of QML delegates. Parent and recursive child working sets can count shared pages twice. Private bytes measure commitment. Neither measures GPU allocation directly. Python tracing started after window creation, so it misses startup allocations and native heaps. Objects are GC-tracked Python objects. Pool activity, timers and named chart views come from discoverable Qt objects. These counts cannot inventory every internal Chromium timer, signal or cache. File counts cover the application's two watchers. A read-only analyst probe counted same-role sessions after each circuit, including itself.

One circuit visits the thirteen destinations with short dwell times, returns to Overview and allows four seconds of recovery. Table sorting and France filtering alternate. Every third circuit attempts a verified CSV preview. Health refreshes and preference updates exercise theme, text size and contrast. Every fourth steady circuit opens a temporary generic table, enables its watcher, replaces its CSV, observes a different active generation, disables monitoring and returns to retail. The first switch includes import. The application closes after a final twelve-second rest. No forced GC runs in the desktop benchmark.

## Short comparisons

The pre-change and post-change two-circuit sessions reached four chart objects and four children from one each. After rest, parent working sets were 469.09 and 448.62 MiB, child totals 362.38 and 360.99 MiB, and parent private memory 944.80 and 804.27 MiB respectively. Private allocation varies substantially within a single run. The initial session recorded Chromium Skia warnings under concurrent windows. The difference cannot be attributed solely to code changes. See the local before-after.png.

The first extended trial recorded 22 total circuits through 505.8 seconds before a long interruption of the host session. Its samples are preserved separately. The repeat starts a new clock. The local comparison.png overlays the first 20 steady circuits of the two attempts, with different preview activity and other host load. No elapsed time from the interrupted trial contributes to the hour target.

## Allocation investigation

* Chart objects and child processes increase during first visits. The desktop retains initialized chart views across navigation. The large swings in private memory were much greater than changes in traced Python allocations. Native heap caching, graphical resources and Windows working-set changes are plausible contributors. No native heap stack trace establishes their relative shares.
* A separate 14-circuit diagnostic compared Qt wrapper counts and Python allocation sites after circuits 2, 8 and 14. The positive Qt wrapper difference at both later checkpoints was one QQuickItem. It did not show growing lists of workers or views. The retained tracemalloc snapshot itself added many tuples, so its object population is excluded from the sustained trend.
* Python package discovery contributed temporary cycles. The diagnostic showed 152 then 154 additional FreezableDefaultDict instances. In a separate interpreter, 300 PySide6 metadata version lookups raised the dictionary count from 14 to 614. A single diagnostic collection reclaimed 2,400 objects and returned the count to 14. This demonstrates collectability of that specific pattern. It does not explain every object in the application.
* System Health previously notified the full checks model on every sample. It now emits a separate resource change so the checks stay in place. Forty alternating pairs measured median synchronous cost of 22.35 ms when also resending the checks and 21.75 ms for sampling alone. The measured difference is small. Avoid claiming a large speedup or proven leak fix. Process sampling still involves synchronous work.
* Timers stop on leaving Health. The bounded history, serialized generic operations, version checks and completion callbacks remain in place. Direct connection counts for Qt signals and allocator fragmentation were unavailable.

## Extended run outcome

**Incomplete.** After two warm-up circuits, 106 complete circuits took 2,479.17 seconds (41 min 19 s), from elapsed 57.804 to 2,536.975. The last partial circuit ended in the log at 2,553.263. The process was absent on resumption. The reason for termination was not established. No restart was requested or performed on resumption. The 60-minute criterion and final 12-second recovery and shutdown of this run are unverified. Separate short runs closed normally.

The complete interval includes 1,378 destination changes across 13 routes, 106 Explorer refreshes, 35 report previews, 106 diagnostic refreshes and 27 generic publications with returns to retail. Each of the 106 analyst probes counted one connection including itself. Watch paths varied between zero and two and returned to zero at every circuit boundary. There were four named chart objects, four to six children, zero or one observed active timer and at most 60 history entries. The sampled pools were idle at checkpoints taken after work. In-flight worker peaks cannot be inferred.

| MiB | First steady circuit | Last complete circuit | Peak across sampled actions |
| --- | ---: | ---: | ---: |
| Parent working set | 490.22 | 443.77 | 505.13 |
| Parent private | 983.50 | 982.27 | 1,054.55 |
| Children working set | 365.98 | 372.62 | 529.70 |
| Children private | 133.04 | 151.71 | 202.71 |
| Summed working set | 856.20 | 816.39 | 980.03 |
| Python traced | 7.53 | 8.22 | 8.23 |

The parent private series rose and fell without sustained linear increase in this interval. Child private memory increased 18.67 MiB between the two checkpoints. Traced memory rose by 0.69 MiB with a second-half fitted slope of +0.029 MiB per minute. The final complete circuit had 145,607 tracked objects. A separate 24-circuit probe including generic switches saw ten additional QQuickItem wrappers and 276 additional FreezableDefaultDict objects at the final checkpoint versus circuit four. This differs from the shorter diagnostic above. The probes retain tracing data and cannot be combined. Continued growth of wrappers and child private memory needs longer observation. Neither a leak nor its absence is established.

Use logs/qa21/trends.png for the measured window, comparison.png for the two interrupted attempts and before-after.png for separate short comparisons. The CPU chart measures parent intervals between checkpoints. Device and renderer activity may affect this workload. Treat these observations as local baselines.
## Phase 21.1 checkpoint 3

**PASS WITH LIMITATIONS for the observed workload.** Compare the medians of the first 35, middle 35 and final 36 completed circuits after warm-up. Each observation follows the same return to Overview. The 106 circuits cover 1,378 destination changes in 41 min 19 s.

| MiB at circuit boundaries | First third | Middle third | Final third |
| --- | ---: | ---: | ---: |
| Parent private bytes | 1,016.9 | 1,038.9 | 940.5 |
| Parent working set | 490.8 | 500.7 | 474.0 |
| Child working sets, summed | 375.9 | 375.2 | 372.6 |
| Child private bytes, summed | 139.9 | 142.5 | 146.2 |
| Traced Python allocations | 7.62 | 7.68 | 8.02 |

Parent memory fluctuated and fell late in the run. The typical child working set held steady. Child private commitment and traced Python allocations rose across thirds. Tracked objects increased from 139,135 to 145,607. Attribution to a particular WebEngine renderer requires per-process identities because the recorder sums all descendants. Python tracing covers allocations after initialization. Four named chart views remained present and both watchers had zero paths at each circuit boundary. The median child count stayed at four across thirds.

The sampled workload gives no evidence of sustained uncontrolled growth in overall process memory. A plateau for child private bytes and Python allocations remains unverified, as do the uninterrupted hour and end-of-run shutdown. The existing evidence supports this limited classification without a further run. The derived statistics are saved in logs/qa21/checkpoint211-memory.json.
