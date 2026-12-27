# Phase 8 security and reliability audit

Assessment date: 2026-12-19. Scope: Python source and tests, SQL migrations and analytical queries, Docker Compose, dependencies, local configuration, notebooks, generated reports, raw/processed identity, and actual PostgreSQL roles. This is a point-in-time local assessment, not a claim of universal security.

## Confirmed findings

| Severity | Finding and evidence | Remediation and verification |
| --- | --- | --- |
| Medium | The installed virtual environment used pip 26.0.1. OSV reported four distinct advisories: `PYSEC-2026-2875`, `PYSEC-2026-2876`, `PYSEC-2026-196`, and `PYSEC-2026-3721`. | Updated pip **inside `.venv`** to 26.3.1. A repeat OSV audit reported zero known vulnerabilities across 131 installed distributions. Direct project dependency pins were unchanged. |
| Medium | Orchestration referenced missing `PipelineInputError` and `PipelineLockError` classes. Source replacement and raw metadata checks were insufficient for mismatched existing input. | Restored errors and strict input, metadata, lock, and dry-run guards in `pipeline.py` and added regression tests. The final suite and dry run pass. |
| Medium | Cleaning's two-file publication could leave a new processed CSV with an old rejected CSV if the second rename failed. | Added backup and rollback for both files. Synthetic injected-rename test confirms previous outputs survive. |
| Medium | SQL analysis report publication could leave a partial set of CSV/JSON/Markdown outputs after a later write failure. | Stage all reports, back up existing outputs, and restore on publish failure. Synthetic failure test confirms preservation. |
| Medium | Migration file trust relied on path resolution without explicitly rejecting link and junction components. | Reject symlink/junction migration roots and path escapes. An actual Windows junction escape test passed; real symlink creation is unavailable on this host. |
| Low | Several input/artifact readers accepted link or junction components before checksum validation. | Added component checks to validation, audit, loader, visualization, and metadata readers. Traversal, external drive/UNC, and actual junction regression tests pass. |

No confirmed critical or high-severity findings remain. Findings describe observed weaknesses in this local application; advisory severity for the four pip issues was reported as medium by the consulted advisory data.

## Verification status

- **Passed:** 118 tests; Ruff; Python compilation; `pip check`; pipeline doctor, dry run, and status; source and processed hashes; exact financial reconciliation; production role/schema verification; isolated writer/analyst negative permission tests; approved SQL restrictions; formula-text escaping; real Windows junction rejection; separate-process pipeline lock; isolated cold run and its production preservation checks.
- **Passed:** Production `datarefine-postgres` inspected healthy, unprivileged, with only a named database volume and `127.0.0.1:5432` host binding. Five migrations and expected table ownership and grants verified. Production retained 1,067,371 transaction items and signed amount £19,287,250.568 (GBP).
- **Passed:** Fifty-three public-intended documentation/report/notebook files and eleven local log files were scanned for configured credential/HMAC values; none matched. Original customer ID fields are absent from processed/rejected schemas and application tables. Aggregate scan found no customer pseudonyms in public-intended artifacts. Pseudonymization is not anonymization.
- **Skipped:** Two real symlink creation tests because Windows denied creating symlinks. No OS security setting or administrator privilege was changed.
- **Unverified:** Docker Scout image vulnerability scan required Docker ID sign-in; it was not performed. The image uses a release tag rather than an immutable digest. File replacement between path validation and open remains possible for an actor with write access to the local workspace. Test-only coverage is below the 85% statement target.

## Dependencies and coverage

The first PyPI advisory service attempt timed out; OSV audit succeeded. The installed environment is recorded in `dependency_audit.json`; its current result is zero known advisories across 131 packages. The specific pip findings and remediation are in `docs/SECURITY.md` and the structured audit JSON. An advisory database can change after this report.

| Package | Installed at discovery | Advisory | Reported severity | Fixed version | Relevance and status |
| --- | --- | --- | --- | --- | --- |
| pip | 26.0.1 | `PYSEC-2026-2875` | Medium | 26.1 | Package installation tooling; fixed locally by 26.3.1. |
| pip | 26.0.1 | `PYSEC-2026-2876` | Medium | 26.1 | Package installation tooling; fixed locally by 26.3.1. |
| pip | 26.0.1 | `PYSEC-2026-196` | Medium | 26.1.2 | Package installation tooling; fixed locally by 26.3.1. |
| pip | 26.0.1 | `PYSEC-2026-3721` | Medium | 26.2 | Package installation tooling; fixed locally by 26.3.1. |

The package installer is relevant to environment setup and dependency installation; it is not used for normal ETL execution. No direct application dependency pin was changed.

The final test run had 118 passed, zero failed, two skipped. Pytest-only statement coverage was 83.13%; branch coverage was 65.79%. Combined with an instrumented warm production run, statement coverage was 87.85% and branch coverage 72.99%. The combined figure is execution evidence, not a replacement for test coverage. Module-level gaps are summarized in `test_summary.json` and `docs/TESTING.md`.

## Isolated reproducibility

The separate cold run started without generated processed data, quality reports, loaded transactions, SQL outputs, charts, or pipeline state. It reused the verified raw workbook. Total elapsed time was **661.123 seconds**, including Excel conversion and database setup, meeting the 30-minute target under the documented conditions. Dataset download, Docker image download, and dependency installation were excluded. All eleven stages passed; 1,067,371 processed and loaded rows, eight approved queries, three charts, and exact financial reconciliation were verified. The isolated container, volume, and workspace were removed; production hashes, run ID, row count, amount, secrets, and container health matched before and after.

Detailed machine-readable results: [security_audit.json](security_audit.json), [test_summary.json](test_summary.json), [reproducibility_benchmark.json](reproducibility_benchmark.json).
