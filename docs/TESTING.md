# Testing and reproducibility

Run from the project root in PowerShell with the project `.venv` active or use the explicit executables below.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs --cov=datarefine --cov-branch --cov-report=json:reports/quality/coverage_final.json --cov-report=term
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q src scripts tests
.\.venv\Scripts\pip-audit.exe --local --vulnerability-service osv
.\.venv\Scripts\python.exe -m datarefine doctor
.\.venv\Scripts\python.exe -m datarefine run --dry-run
.\.venv\Scripts\python.exe -m datarefine status
```

The final Phase 8 pytest run had **118 passed, zero failed, two skipped** in 35.96 seconds. Both skips are real Windows symlink creation tests; the host denied symlink creation. Junction traversal and a separate-process Windows file-lock test passed. Statement coverage from pytest alone was **83.13%** (2,799/3,367), and branch coverage was **65.79%** (704/1,070). A separate instrumented warm production run, combined with the test data, exercised **87.85%** of statements and **72.99%** of branches. The latter figures must not be described as test-only coverage. Module-level detail is available in the local Git-ignored `reports/quality/coverage_final.json`.

Tests use isolated temporary files, synthetic CSVs, and isolated PostgreSQL test databases for write or failure cases. They cover dataset identity and stale metadata, pseudonymization, exact `Decimal` arithmetic and `NUMERIC(18,3)` limits, SQL allowlisting and parameters, real role permissions, CSV formula escaping, staged-output rollback, lock contention, and isolation configuration. Production integrity checks are read-only. Do not run destructive cases against the production database or dataset.

`scripts/benchmark_isolated.py` performs a guarded cold run in a new temporary workspace and Docker Compose project. It copies the verified workbook, source, SQL, and configuration, creates separate secrets, database storage, output directories, state, and logs, and checks production identity before and after. The completed run took **661.123 seconds** end to end, below the 30-minute target; the pipeline stage total was **654.016 seconds**. It included workbook conversion and PostgreSQL setup. It excluded dataset download, Docker image download, and dependency installation. It removed only the temporary project and volume it created. See the benchmark JSON for stage timings and preservation checks.

Coverage gaps remain in acquisition failure handling, Docker/bootstrap provisioning, visualization edge paths, and pipeline-state failure branches. The real symlink behavior and image vulnerability scan remain unverified in this environment. The coverage target is met only with instrumented production execution; the automated suite alone remains below 85% statement coverage. Review these limitations before describing the project as fully tested.

## Prepared GitHub Actions workflow

`.github/workflows/ci.yml` defines three jobs on `ubuntu-24.04` with Python 3.14 and pinned checkout/setup-python action commits. It runs for pushes to `main` or `master`, pull requests, and manual dispatch. The Python quality job installs the pinned project dependencies, runs Ruff, compilation, `pip check`, and synthetic tests with coverage. It excludes the three PostgreSQL-dependent test modules because no database is started in that job. The integration job creates a random local `.env` in its disposable runner, starts an isolated PostgreSQL 17.12 container on loopback port 55432 without a host volume, provisions restricted roles, applies five migrations, verifies an empty schema, then runs the available Linux suite with synthetic fixtures and coverage. These test jobs omit the optional Qt installation, so Qt-dependent tests can skip. The dependency job includes GUI, GUI test and packaging extras plus psutil. It checks installed distributions against OSV and excludes the local editable project. A service failure cannot establish a clean result.

The workflow has read-only repository permissions and no production database, HMAC key, dataset, Docker volume, or Windows drive path. Two Windows-only junction tests are expected to skip on Linux; real symlink tests should run if the runner permits them. Its action refs are full commit SHAs for checkout v7.0.1 and setup-python v7.1.0, verified against the corresponding upstream tags. The GitHub-hosted workflow has **not** run because no remote repository exists. Local tests and workflow syntax checks are evidence for preparation, not remote CI success. The default branch must be confirmed at publication; the workflow currently allows both `main` and `master` pushes.

## Phase 21 regression run

On Windows with the project environment, the native application dependencies and Docker available, enable the disposable table integration tests. From the repository root, use the following PowerShell commands in a dedicated session. Keep generated measurements under ignored logs.

```powershell
$env:DATAREFINE_TEST_TABLES = '1'
New-Item -ItemType Directory -Force logs/coverage | Out-Null
@'
[run]
branch = True
patch = subprocess
source = src/datarefine
parallel = True
'@ | Set-Content -Encoding ascii logs/coverage/run.ini
.\.venv\Scripts\python.exe -m pytest -q -rs --cov=src/datarefine --cov-branch --cov-config=logs/coverage/run.ini --cov-report=json:logs/coverage/run.json
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pip check
```

| Run | Passed / failed / skipped | Statements | Branches |
| --- | --- | ---: | ---: |
| Initial, ordinary instrumentation | 378 / 1 / 2 | 73.19% | 60.64% |
| First expanded suite | 415 / 0 / 2 | 73.26% | 60.78% |
| Same suite with child measurement | 415 / 0 / 2 | 80.64% | 64.55% |
| Final with child measurement, 177.88 s | 424 / 0 / 2 | 85.68% | 71.56% |

The last run executed 7,175 of 8,374 statements and 1,766 of 2,468 branches. Child instrumentation captures Python code exercised by native GUI tests. The method change accounts for much of the difference. Separate diagnostic applications and timed workloads contributed no coverage. Two real symlink tests in test_acquisition and test_security skipped because creation was unavailable. Junction tests ran.

Selected statement coverage includes privacy and inventory 100%, tabular source 98.3%, storage 92.3%, GUI tables 90.2%, preferences 88%, monitor 87.1%, profiling bins 86.4%, health 79.6%, explorer 71.3%, pipeline state 69.1% and sync engine 41.2%. Priorities include retail worker interruption, startup recovery, database outages and error branches. The native synchronization benchmark is separate evidence. Full file detail is in local logs/qa21/final.json.
