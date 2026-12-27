# Phase 22 · Windows x64 local development build

**Private development use only.** Public distribution is blocked. See [release readiness](RELEASE_READINESS.md) and [PostgreSQL security](DOCKER_SECURITY_CHECKPOINT.md). No database image is bundled or selected by the build.

## Run it

Open `dist\DataRefine\DataRefine.exe`. Keep the entire directory together, including the console companion, Notices and _internal. The pre-existing executable in the repository root is the separate checkout launcher. No installed Python is required by the frozen process. The packaged UI uses the same QML and locally hosted ECharts resources as the source application.

The desktop reads validated artifacts from an external workspace. Connect this checkout once using the command below from its root. This writes just the absolute checkout path to the current user's profile. A conflicting association is preserved.

```powershell
.\scripts\connect_windows.ps1
.\dist\DataRefine\DataRefine.exe
.\dist\DataRefine\DataRefineCLI.exe --help
.\dist\DataRefine\DataRefineCLI.exe status
```

The CLI is also available through the original `python -m datarefine` workflow. Use the console executable for terminal output and exit codes. Only the standard GUI automatically starts on double-click. Routine navigation does not request a pipeline run. Running processing, provisioning and live monitoring still requires the corresponding external workspace and services.

## Storage and prerequisites

* Use a trusted, writable local checkout. The local association is `%LOCALAPPDATA%\DataRefine\LocalBuild\workspace.txt`. Close both programs before switching workspaces. A process-specific `DATAREFINE_WORKSPACE` absolute local directory overrides that association. Do not point the app at untrusted files or change workspaces during execution.
* With neither setting, the app creates an empty per-user workspace in LocalBuild\workspace. A fresh copy cannot display the existing retail reports without those external artifacts. Keep .env, reports, managed data, logs, journals and locks in the selected workspace. No credential migration is performed. Desktop preferences are separate in LocalBuild\preferences\desktop.json. Working files never need to be written into the installed program directory.
* Live retail queries require the existing configured PostgreSQL service and analyst credentials. Local report viewing can work offline. Docker Desktop and Compose remain external prerequisites for Docker-backed operations. Full processing needs the trusted project files, including stage identity inputs, SQL, Compose configuration, raw inputs and existing environment settings. Keep the checkout and packaged code at matching revisions. Rebuild after source changes.
* Windows x64, compatible graphics drivers and Microsoft Visual C++ x64 runtime support are expected. Do not disable WebEngine sandboxing. The build does not install a service or change Windows security settings.

## Rebuild

Run from the project root with the existing GUI environment. The local build used Python 3.14.4 x64, PySide6 6.12.1, PySide6-WebEngine 6.12.1.140 and PyInstaller 6.22.3. For a new build environment install the runtime, packaging and GUI extras and the telemetry dependency into the virtual environment.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[gui,packaging]" psutil==7.2.2
.\scripts\build_windows.ps1 -UseCheckout
```

For a deliberate replacement close both programs and add `-ReplaceBuild`. Reserve dist\DataRefine for generated files. PyInstaller replaces its contents. The wrapper invokes windows/DataRefine.spec, checks the resulting architecture and embedded modules, compares GUI asset bytes, gathers notices from installed distributions and checks for prohibited paths and configured secret literals. The scan does not prove that arbitrary secrets cannot occur in compressed data.

## Targeted verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_windows_packaging.py
.\dist\DataRefine\DataRefineCLI.exe --verify-desktop
```

Run the desktop check with a configured workspace, healthy database and an interactive desktop. It opens the native window, switches routes, waits for chart callbacks, tests settings in a disposable directory and closes the application. It saves a new verification JSON file under LocalBuild. The report contains aggregate pass indicators. Exit code zero requires an online dashboard. The test does not exercise write workflows, all interactive controls, or unattended operation.

The executable is unsigned. The Python license, project MIT license, distribution notices and chart licenses accompany the application. Complete native and Qt/Chromium licensing review, code signing and clean-machine testing remain outside this local checkpoint.

## Local checkpoint · 27 December 2026

* The x64 GUI executable occupies 18,962,055 bytes (18.08 MiB). Keep all 4,841 files together, totaling 714,514,222 bytes (681.41 MiB). GUI SHA-256 is `9ebb18c50991ccfd88480e61982b1f5d66f0e13c5678d9a16e702b882e77477c`.
* Both packaged entry points passed the desktop check. All 13 page objects became visible, and each page returned a nonempty frame. The animated Overview reported Rendered. Profiling, Cleaning, and four Business routes returned chart completion titles. The existing analyst connection succeeded. Temporary preferences saved and reloaded, and the event loop exited with code zero.
* Normal GUI launch from outside the checkout with Python removed from PATH succeeded twice. Windows restored a 1000 × 654 client area exactly. An earlier 653-pixel height saved as 654, so odd heights can differ by one pixel. The initial external harness needed a Windows environment-key casing correction. The console help and status checks passed. Five packaging tests and targeted Ruff checks passed.
* The local scan found none of five configured credential literals. The three bundled CSVs are Matplotlib examples. No private transaction data, .env, development log, Docker volume or PostgreSQL image was included. Build warnings mentioned an unused Qt Labs asset-downloader plugin and optional mx.DateTime, pysqlite2 and MySQLdb imports. The tested PostgreSQL and QML paths worked.
* Private evidence is in logs/checkpoint22.json. Only packaging checks were run. Pipeline execution, database writes, synchronization, clean-machine installation and public release clearance were outside this checkpoint.
