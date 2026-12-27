# Single-command pipeline automation

## Architecture and stages

`python -m datarefine` runs the existing stage scripts in a fixed dependency graph. The CLI and orchestration live in `src/datarefine/cli.py` and `src/datarefine/pipeline.py`; typed stage records are in `pipeline_models.py`, and read-only artifact validation plus stage identities are in `pipeline_state.py`. Existing cleaning, loading, SQL, and chart implementations remain their source of truth.

The eleven ordered stages are environment validation → acquisition and conversion → raw CSV validation → profiling → cleaning → independent audit → PostgreSQL setup/verification → transactional loading → SQL analysis → visualization and executive reporting → final verification. A failed stage blocks all later stages. The database setup stage depends on environment validation; loading requires both the audit and infrastructure. Each stage records timestamps, elapsed time, status, artifact hashes, and a component identifier when the earlier phase provides one.

## Commands

Run from the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m datarefine --help
.\.venv\Scripts\python.exe -m datarefine doctor
.\.venv\Scripts\python.exe -m datarefine run --dry-run
.\.venv\Scripts\python.exe -m datarefine run
.\.venv\Scripts\python.exe -m datarefine run --input data/raw/online_retail_ii.csv
.\.venv\Scripts\python.exe -m datarefine status
```

`--input` accepts only the canonical `data/raw/online_retail_ii.csv` source for this audited Online Retail II identity. Arbitrary CSVs are unsupported because cleaning policy, checksums, and the loaded database are bound to this dataset. Traversal, symlinks, wrong extensions, oversized inputs, invalid CSV structure, and mismatched source metadata are rejected. If the default CSV is absent, the acquisition script may convert an existing approved workbook or acquire it using its established workflow. A present CSV with a mismatched identity is never overwritten by orchestration.

`doctor`, `status`, and `run --dry-run` inspect state without starting containers, applying migrations, writing reports, or changing data. Doctor reports passed, warning, and blocking checks for Python, `.venv`, exact pinned dependencies, configuration, HMAC, Docker/Compose/engine, PostgreSQL and roles, directories, disk, and source identity. Dry-run lists stage actions and blockers. Status validates current artifacts and shows the last successful orchestration ID.

## Environment and identity

Use `.venv`, the pinned requirements, a local `.env` with the existing 32-byte-or-longer customer HMAC key and database role credentials, Docker Desktop with Linux containers, and at least 2 GiB free disk. Production uses the existing `datarefine` identity. The CLI never creates or overwrites `.env` and does not print its secrets. The duplicate policy is fixed at `flag`; it is not exposed as a CLI option.

Artifact reuse checks recorded source and output SHA-256 values, input checksums, stage code, approved configuration, and component validation. The first orchestration run adopted the previously audited cleaning and database outputs only after their source, processed, rejected, audit, database-row, and exact monetary identities passed read-only validation. It then wrote a stage fingerprint baseline. Subsequent runs require that baseline to match. Profiling, SQL, and visualization were regenerated once to establish code-bound identities. A changed processed dataset with a prior completed database load blocks automatic replacement; a reviewed replacement or incremental loading policy would be needed.

The top-level orchestration ID links the existing acquisition source checksum, profiling report hash, cleaning run ID, audit run ID, database load run ID, SQL summary hash, and visualization run ID in `reports/pipeline/pipeline_run_summary.json`. The readable companion is `reports/pipeline/pipeline_execution_report.md`. The cache is `reports/pipeline/stage_cache.json`. These files contain aggregate facts and checksums, never customer records or secrets.

## Failure, locking, and logging

The pipeline stops after a failed stage, records its exception type without the potentially sensitive message, marks later stages blocked, and returns a nonzero exit code. Failed runs write a separate JSON in `reports/pipeline/failed_runs/`; the last successful report stays in place. An interrupted stage also releases the lock. The pipeline is **not** one distributed atomic transaction: cleaning/report stages retain their own staged or atomic publication, while the database loader retains its transaction and advisory locking.

`logs/pipeline.lock` holds a nonblocking, one-byte operating-system file lock (`msvcrt` on Windows, `fcntl` on Unix). The OS releases it on normal exit or process death, so an abandoned lock file is harmless. Only one orchestrator can write these local artifact directories at a time; standalone scripts run outside this lock. Existing database loading locks still apply. `logs/pipeline.log` records run IDs, stage progress, durations, reuse reasons, and sanitized failure types; local logs are Git ignored. Subprocess output is suppressed at the orchestration boundary to avoid leaking row-level data or configuration.

## Measurements and limits

The first Phase 7 run reused the already audited cleaning, audit, PostgreSQL setup, and database load, while executing profiling, SQL analysis, and visualization. Its measured duration was **100.090 seconds**. This is a partial-reuse orchestration run, not a cold run. The fully warm repeat took **22.323 seconds** and reused all eligible stage outputs. Each run still performed raw CSV validation and final reconciliation.

Phase 8 added guarded isolation settings for a random Compose project and container identity, separate host port and named volume, separate local credentials and HMAC key, and a temporary output/state/log tree. Production defaults remain unchanged. `scripts/benchmark_isolated.py` validates the isolation identity, copies the verified workbook into a temporary workspace, runs all eleven stages with no prior processed or loaded data, verifies production before and after, and removes only the resources it created.

The isolated complete run took **661.123 seconds** end to end, including workbook conversion, PostgreSQL setup, and workspace copy; the pipeline itself took **654.016 seconds**. Dataset download, Docker image download, and dependency installation were excluded. All 1,067,371 lines were converted, cleaned, audited, and loaded; eight SQL queries, three charts, and the executive report were generated. Exact financial reconciliation and production preservation checks passed. This met the 30-minute target under the measured conditions. See `reports/quality/reproducibility_benchmark.json` and `docs/TESTING.md` for stage timings and limits.

## Troubleshooting

- If doctor reports a missing dependency, recreate `.venv` from pinned requirements and rerun `pip check`.
- If Docker or PostgreSQL is unavailable, start Docker Desktop and rerun `doctor`; `status` and dry-run do not start it.
- If source identity fails, inspect `reports/quality/dataset_metadata.json` and the original files. The orchestrator refuses to replace an existing mismatched CSV.
- If cleaning or audit identity changed after a successful load, stop and review a replacement or incremental-loading policy. Do not delete the volume or rerun cleaning into the existing load blindly.
- If a lock error appears, wait for the active orchestrator to finish. A stale lock file alone does not prevent the next run.

## Monitor integration

Append `--events` to doctor, status, run or run --dry-run for the [versioned monitor protocol](PIPELINE_MONITOR.md). Human-readable commands remain supported. Structured inspection holds the OS lock, so wait for any active writer. Processing records a bounded aggregate journal in ignored local logs. Cooperative cancellation stops at stage boundaries and keeps the successful manifest intact. Profiling also verifies or generates the distribution supplement, with a separate generator fingerprint. Standalone commands do not initiate live dashboard synchronization.

## Isolated retail synchronization

The desktop holds the authoritative root lock while a structured child runs the standard event protocol in a fresh generation. The monitored acquisition branch binds a captured CSV digest to explicit isolated metadata. It never claims workbook conversion for the external CSV. Nested stage processes receive closed stdin so only the coordinator consumes cancellation requests. See the [synchronization guide](REAL_TIME_SYNCHRONIZATION.md).
