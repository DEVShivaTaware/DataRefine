# Packaging assessment for Phase 22

No packaged executable was built during Phase 21. The existing Windows launcher starts a checkout. Preserve that workflow while evaluating packaging.

| Area | Requirement before distribution |
| --- | --- |
| Entry points | Exercise python -m datarefine gui, CLI commands and worker launches. A frozen executable cannot assume that sys.executable accepts the Python interpreter flags used by the monitor and isolated workers. |
| Python | Reproduce the pinned runtime, GUI extras and package metadata used by importlib.metadata. Decide whether optional process telemetry via psutil ships. Keep scanners, pytest and build tools out of the runtime. |
| Qt | Include Windows platform plugins, Qt Quick, Controls Basic, Dialogs, layouts, PDF, WebEngine Quick, QtWebEngineProcess, ICU data, resource packs, locales, QML and fonts. Confirm native dialog focus, GPU recovery and local resource loading on a clean account. Preserve sandbox protections. |
| Local resources | Bundle all QML, index.html, chart scripts, Apache ECharts, its license and NOTICE, the SQL inventory and migration assets used by supported commands. Verify file-based URL constraints inside the packaged layout. |
| External dependencies | Docker Desktop with a healthy Linux engine, approved PostgreSQL image, local storage and configured roles remain prerequisites for live database workflows. An offline report view does not make the full product standalone. |
| Storage | Separate read-only installed resources from per-user preferences, journals, logs, temporary snapshots and reports. Do not package raw or processed datasets, secrets, managed databases or private evidence. |
| Legal and identity | Retain the project's MIT license, separate UCI attribution where applicable, Apache notices, and reviewed redistribution terms for Python, Qt, Chromium and native dependencies. Obtain a suitable original multi-resolution ICO, signing arrangements and version metadata before release. |

## Preference migration proposal

The current logs/preferences/desktop.json is suitable for the writable development checkout but could be cleared with logs or shared across users. In Phase 22 resolve a per-user directory through Qt AppLocalDataLocation. Create a private settings subdirectory outside the install tree. If there is no profile there, offer a one-time import from an explicitly selected trusted checkout. Reject links and oversized files. Validate through the existing versioned reader, clear unavailable dataset IDs, clamp geometry, keep monitoring disabled and publish through the existing atomic writer. Reopen and compare before accepting. Leave the original intact. Do not migrate credentials or database storage through preferences.

Packaging is gated by the [readiness decision](RELEASE_READINESS.md).
