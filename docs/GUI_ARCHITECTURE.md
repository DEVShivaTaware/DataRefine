# Desktop architecture • Phase 17

The Windows preview runs from an editable checkout. After the [base setup](../README.md#install-and-run), use PowerShell from the project root.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[gui,gui-test]"
.\.venv\Scripts\python.exe -m datarefine gui
.\.venv\Scripts\python.exe -m pytest tests/gui -q
```

## Execution and trust boundaries

The CLI imports Qt only for the gui command. The application initializes WebEngine before the QGuiApplication. Each engine owns one Controller with a private QThreadPool. A Reader constructs a fresh aggregate snapshot and then checks analyst connectivity. The worker passes a result through a queued signal. Only the GUI thread updates QML. The busy flag suppresses duplicate work. Shutdown waits for outstanding reads and the connection attempt.

Loading displays skeletons. During refresh the previous view stays visible until the replacement arrives. Missing files, mismatched identities and validation failures have separate notices. Raw exception text never enters the view. Failed connectivity leaves valid reports visible with an unavailable database badge. The health check verifies connectivity only. Use CLI status to investigate freshness. Only [Pipeline Monitor](PIPELINE_MONITOR.md) can request a processing run. A QProcess coordinator owns the allowlisted CLI operation, drains bounded frames and signals verified run and source identities. A worker prepares a coherent replacement for the report providers. Explorer issues its own restricted query after publication. The monitor uses native QML without another WebEngine instance.

## Dataset Explorer

Each engine also owns an Explorer controller. Its two read workers use independent
read-only analyst transactions. Its separate export pool receives the selected
page and a validated local destination. The native QML table receives display
strings and flags. No Explorer data crosses into WebEngine. Explorer retains read-only access and does not initiate processing. See [query and export design](DATASET_EXPLORER.md).

## Raw profiling

The engine owns a Profiles controller. The first visit triggers a QRunnable
and the circular arrow revalidates the local reports. The controller ignores
duplicate requests, checks the response generation on the GUI thread and
invalidates outstanding deliveries before waiting for shutdown. QML retains
the last accepted projection across navigation. Failed verification clears
the projection and selects a fixed missing, stale or invalid report notice.

The [profiling dashboard](DATA_PROFILING_DASHBOARD.md) separates file and
statistical checks in profile_data.py from the display projection in
profile_views.py. A lazy ProfilePlot reuses the local chart page. Only the
active chart model crosses the URL fragment. The document has no Python
bridge or general file interface. No database queries or profiling jobs
originate from this page. The profiling stage binds the distribution supplement to both the raw profile and the new pipeline manifest.

## Historical cleaning and audit

The engine owns a Cleaning controller using the same queued worker contract
as Profiles. First navigation and explicit refresh read the bounded report
set in clean_data.py. Validation reuses the raw profile checks, engine rule
catalog and audit comparisons. clean_views.py projects a separate snapshot
of approved aggregates. The page caches this snapshot across navigation.
The worker rejects stale generations, coalesces requests and drains before
shutdown. Failed validation clears the previous data.

One lazy ProfilePlot displays the active chart using local ECharts resources.
The audit export accepts only operation indices, builds rows from the
controller's own copy and uses the shared atomic CSV writer on a worker.
There is no cleaning database session or pipeline invocation. See the
[evidence contract](DATA_CLEANING_DASHBOARD.md#evidence-and-trust-boundary).

## Shared business analytics

The engine owns a single Analytics controller for routes 5–8. Its worker
reads a fixed allowlist through the existing confined 512,000-byte reader.
business_data.py reuses Overview validation, checks exact CSV headers,
compares stage and report identities and rechecks the pipeline manifest
at the end of the read. Row limits in query order are 120, 300, 8,000,
3, 120, 8,000, 7 and 8,000. Stock codes, descriptions, segment names,
numbers and market labels have separate constraints.

business_views.py assembles a generation of retail aggregates. Its frozen
containers and nested data stay under the controller's ownership. The
queued result handler rejects old tokens and swaps one reference on the
GUI thread. Refreshes coalesce. Failure preserves the previous results and
timestamp, marks the page stale and disables export. On shutdown the
controller drains the worker pool and cancels pending writes.

One BusinessPage and one lazy ProfilePlot serve all four routes.
BusinessTable reuses a pool of 25 rows. Its capacity in columns comes from
the widest approved table. Invisible rows have empty bindings. Analytics
retains one default first page per route within the current generation.
Changing the verified generation drops these projections before delivery.
A cache hit on an earlier, stale snapshot cannot enable export.

Readiness inspection can share successful setup evidence for identical
settings while holding the pipeline lock. Its context-local digest map is
rechecked against disk before results are emitted and discarded even on
failure. No results are shared across requests or used by processing.
See [memory and readiness investigation](GUI_PERFORMANCE_OPTIMIZATION.md).
 Only a
bounded table page and a small chart model cross into QML. Encoded JSON
is parsed by the local chart document. Tooltips use canvas rich text,
never HTML. No WebChannel, SQL input or remote resource is required.
The shared AggregateController handles native overwrite requests and
atomic CSV publication for both audit and analytics exports.

The synchronization coordinator requests refresh after a consistent publication. Phase 19
will need independent schema and currency contracts for imported data.
The current adapter explicitly requires the retail GBP manifest.
See [business analytics](BUSINESS_ANALYTICS_DASHBOARD.md).

## Overview aggregate contract

- reports.py reads fixed paths under reports, rejecting links, junctions, escapes and reads above 512,000 bytes per file. Use a trusted checkout. Path checks cannot prevent a concurrent local file swap.
- snapshot.py checks the completed pipeline summary, artifact hashes, processing identity, loading and audit IDs, analysis summary, visualization manifest, database reconciliation and cleaning summary. Only monthly and country CSVs enter the dashboard. The optional cold benchmark is checked for successful status, matching row count and plausible duration. Warm timing requires reused cleaning, loading, analysis and visualization stages.
- Monthly values reconcile in Decimal before conversion for plotting. At most 120 contiguous months and 300 unique countries are accepted. The first and last months must be partial for this dataset. RFM totals, country gross, product thresholds, row retention, description counts and signed amounts are checked before display. Local hashes cannot authenticate a coordinated replacement of reports and manifests.
- Only month labels and numeric gross and net values reach the local ECharts page via a URL fragment. Cancellation is their difference at three decimals for plotting. The page reuses its canvas on fragment changes and observes resize. The view restricts navigation, disables remote access, popups and clipboard access, and exposes no Python bridge. Local scripts use canvas and rich-text tooltips. Other charts use native QML and bounded aggregate labels. No transaction data, credentials or customer keys enter the view.

See [design and metrics](GUI_DESIGN_SYSTEM.md) and [verification](GUI_TESTING.md).

## Dependencies and redistribution

Windows Python 3.14.4 was used with PySide6, Essentials, Addons and shiboken6 6.12.1, WebEngine and PDF 6.12.1.140, pytest-qt 4.5.0 and PyInstaller 6.22.3. Qt Quick, QML, SVG, WebEngine and WebChannel imports succeeded. The optional packaging extra installs PyInstaller for future work. A frozen executable, helper processes, Chromium locales and plugins still require packaged testing.

DataRefine retains [MIT](../LICENSE) and [UCI attribution](DATA_DICTIONARY.md). The [Apache ECharts npm distribution](https://registry.npmjs.org/echarts/6.1.0) was checked against registry SHA-512 integrity. Keep its [Apache 2.0 license](../src/datarefine/gui/resources/charts/LICENSE), [NOTICE](../src/datarefine/gui/resources/charts/NOTICE) and bundled notices with copies. The unmodified minified script has SHA-256 `b66b25aeb4df84e33199dc21694014d336d222cbd9deb0e5a7c14bd6aa0d0fd0`.

Before shipping binaries, inventory the actual Qt modules and Chromium components. Review [Qt licensing](https://doc.qt.io/qt-6/licensing.html) and [WebEngine third-party terms](https://doc.qt.io/qt-6/qtwebengine-licensing.html). For LGPL distribution preserve notices and license texts, provide required corresponding library sources and modifications, and support replacement and debugging of linked libraries. Review GPL-only modules separately or obtain suitable commercial terms. Include Chromium notices and satisfy component-specific obligations. pytest-qt is MIT. PyInstaller has a GPL exception for application bundles. These tools do not clear third-party redistribution obligations.

## Database and report controllers

Routes 9 and 10 lazily instantiate DeskPage and retain one page apiece. Separate Desk instances each use a single-worker queue and an interrupt pool for libpq. The active job object identifies its generation. New requests cancel obsolete work and clear pending tasks. The GUI accepts only its current job and publishes the full replacement model together. A failed refresh flags the retained model. On quit the application interrupts pending reads and drains both pools. The view never owns connection parameters or arbitrary filesystem access.

The existing verifiedRefresh signal requests new data on initialized pages. During an export a pending refresh waits for publication. Monitored publication uses a separate generationRefresh signal after installing the verified bundle. catalog.py owns retail relations and SQL definitions. library.py owns categories, format restrictions and report identities. The shared desk controller owns generation checks and export selection outside QML. See [database](DATABASE_EXPLORER.md) and [report](REPORT_CENTER.md) contracts.

## Isolated retail synchronization

Live owns the Qt watcher, two timers, one worker and one pending bit. sync_bundle prepares every dashboard, catalog and report model before publication. Live.install advances tokens, resets obsolete query pages and issues generationRefresh. Chart updates reuse the existing local WebEngine views. The workspace lease lasts through shutdown. See the [synchronization guide](REAL_TIME_SYNCHRONIZATION.md).

## Generic tables in Phase 19

The [generic import route](DYNAMIC_DATASET_IMPORT.md) keeps the existing sidebar. Tables owns one serialized Qt worker, a workspace lease, a bounded draft and one pending change. QML receives sanitized presentation models. Declining a switch or failing verification keeps the earlier verified view available. Opening the generic workspace hides retail surfaces. Returning to retail unloads the generic workspace and stops its watcher. Existing CLI behavior is unchanged.


## Phase 20 desktop settings and health

Desktop provides the versioned global [preference schema](APPLICATION_SETTINGS.md) before QML loads. Only the launcher opts into disk persistence. Settings and Health share one route loader while the generic workspace retains its state. The diagnostic worker checks dataset identity before delivery. The visible health panel owns the sampling lifetime. JSON export uses the existing guarded destination and atomic writer. Help uses local plain text.
