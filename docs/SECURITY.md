# Security architecture and Phase 8 review

## Scope and trust boundaries

DataRefine accepts one approved UCI Online Retail II workbook and its derived CSV. The raw files remain local and Git ignored. The Python pipeline validates size, extension, schema, path, checksum, and stage metadata before processing. Processed rows cross into PostgreSQL only after an independent audit. Approved read-only SQL produces aggregate reports and charts. Local `.env`, raw data, processed data, rejected data, logs, and database storage are outside the public repository boundary.

The threat model includes malformed or replaced input files, traversal through paths or Windows junctions, stale or corrupted metadata, untrusted CSV text opened in a spreadsheet, SQL injection through CLI inputs, overprivileged database roles, concurrent runs, partial publication, and accidental publication of credentials or customer identifiers. This is a local portfolio pipeline; it is not an Internet-facing service or a multi-user access-control system.

## Controls

- **Paths and artifacts:** Approved input/output roots are checked before file use. Parent traversal, external absolute paths, wrong extensions, symlink or junction components, malformed CSV headers, oversize files, mismatched hashes, stale metadata, and incompatible stage fingerprints are rejected. Outputs use temporary files and replacement; cleaning and analysis publication restore prior reports if a later rename fails. Source and processed identities are checked at each dependent stage. A local attacker who can replace a file between validation and use remains a time-of-check/time-of-use risk; run in a trusted local workspace.
- **Secrets:** `.env` holds locally generated database passwords and the customer HMAC key. It is ignored by Git. `.env.example` has placeholders. Connection helpers build structured URLs and sanitize connection failures; the CLI records exception types rather than sensitive messages. Do not commit `.env`, local logs, virtual environments, raw/processed/rejected data, or database volumes. Rotate a credential if its value is ever exposed; changing `.env` alone does not update a PostgreSQL role password.
- **Customer privacy:** The original `Customer ID` is replaced with a deterministic HMAC pseudonym for nonblank values. Blank IDs remain null. Original identifiers are absent from processed and rejected schemas and application database columns. Public analytical outputs are aggregate only. Pseudonymization is **not anonymization**: the key permits repeat linkage, and aggregate releases still need privacy review.
- **Database:** Bootstrap administration is limited to setup and explicit verification. The migration role owns the application schema and tables without superuser or role-management rights. The writer has required `SELECT`, `INSERT`, `UPDATE`, and database `TEMPORARY` for session staging; it has no `DELETE`, `TRUNCATE`, schema `CREATE`, or role-management grant. The analyst has `SELECT` and no write or staging grant. The production role verifier and isolated permission tests check actual privileges. Loading uses a transaction and advisory locking.
- **SQL:** Application values use bound parameters. Dynamic identifiers use `psycopg2.sql.Identifier`; analytical SQL is restricted to an approved set of files and runs with the analyst role in a read-only transaction. Static migration SQL is trusted repository code, checksum-verified, and applied only by the migration owner. The CLI does not accept arbitrary SQL.
- **CSV:** Spreadsheet-facing text beginning with `=`, `+`, `-`, `@`, tab, or carriage return is escaped when serialized for reports. Numeric negative values retain their numeric meaning. Escaping presentation CSV does not alter PostgreSQL analytical results.
- **Infrastructure:** Compose binds PostgreSQL to `127.0.0.1`, uses the `postgres:17.12-bookworm` image tag, a named data volume, and a health check. The observed container is healthy, unprivileged, and has no Docker socket mount. The tag pins a release but is not an immutable digest. An isolated benchmark uses a validated random Compose identity, port, volume, credentials, output tree, and state directory; production defaults remain unchanged.
- **Dependency review:** The installed virtual environment was audited with `pip-audit` against OSV. Four distinct 2026 pip advisories affected pip 26.0.1; pip was updated within `.venv` to 26.3.1. The subsequent audit found zero known advisories in 131 installed packages. This is a point-in-time advisory result, not a guarantee that no vulnerabilities exist.

## Phase 8 results and limitations

See [security_audit.md](../reports/quality/security_audit.md), [test_summary.json](../reports/quality/test_summary.json), and [reproducibility_benchmark.json](../reports/quality/reproducibility_benchmark.json) for evidence, findings, test counts, and the isolated cold run. The complete cold run took 661.123 seconds and included conversion and database setup, but excluded dataset download, Docker image download, and dependency installation. Production source and processed hashes, database run ID, row count, signed amount, secret values, and container health matched before and after isolation.

Two real Windows symlink creation tests remain skipped because this host did not permit creating symlinks. Windows junction escape tests ran. Docker Scout was available but could not scan the image without a Docker ID sign-in, so container vulnerability status remains unverified. A Python test run covered 83.13% of statements and 65.79% of branches; instrumented production execution raised observed coverage to 87.85% and 72.99%, respectively. Important remaining test gaps include acquisition failures, Docker provisioning, and pipeline state failure branches.

## Responsible reporting

Report a suspected vulnerability privately to the repository owner with the affected component, reproduction steps using synthetic data, and potential impact. Do not include actual dataset rows, passwords, HMAC keys, or customer pseudonyms in the report. Avoid opening a public issue containing an exploitable secret or private data.

## Desktop processing boundary

Only Pipeline Monitor offers confirmed execution through a fixed QProcess argument list and the checkout interpreter. Trust the local checkout, installed dependencies and Docker executable. No report or log value selects executable code. The closed event vocabulary excludes exception text, secrets, file paths and customer data. Raw stderr is discarded. The OS lock, staged publication and role-scoped transactions remain authoritative. Never share local logs or screenshots without review. See [monitor recovery limits](PIPELINE_MONITOR.md).

## Desktop catalog and report exports

Only reviewed SQL definitions with pinned normalized digests run in the [workspace](DATABASE_EXPLORER.md). SQL parameters never select executable text. Approved column lists omit customer identifiers and keys. The [report inventory](REPORT_CENTER.md) rejects non-inventory paths, checks local manifests and treats unverified history as summary-only. PDF is rendered to a local bitmap, text uses plain Qt controls, and SVG is disabled. No URL navigation, external viewer or new WebEngine bridge is used.

Native save selections must be local and outside the checkout. Destination type, extension, links and previous file identity are checked before publication. CSV text is formula-escaped. Local hashes cannot defend against coordinated replacement of files, code and manifests. Use trusted local directories. Same-user concurrent directory replacement and malicious binary parser inputs remain risks.

## Isolated retail synchronization

Restrict logs to the local user. It holds private CSV copies, credentials, workspace HMAC material and recovery evidence. Git ignores it. Treat application code, Docker and local workspace ownership as trusted. The fixed retail path rejects links and multiple hard links. Only bounded status categories and approved aggregates reach the sync panel. The workspace lease, root lock, isolated loader transaction and manifest checks have separate roles. Filesystem permissions remain essential against local races. See the [synchronization guide](REAL_TIME_SYNCHRONIZATION.md).

## Generic tables in Phase 19

The generic workspace is private and local. Only import files you are authorized to inspect. Sensitive detection is heuristic. Preview values can appear before manual classification, so inspect privately. Mark protected columns before full review. Only public projections enter the processed table, statistical distributions and chart selectors. Exact source copies, paths, cleaning settings and isolated credentials remain in the ignored workspace. Aggregate counts, headers and user-chosen names can themselves be sensitive. They receive no differential privacy protection. Protect the filesystem and Docker administrator account. This feature does not provide encryption at rest, a sandbox for hostile local users, automatic PII discovery, or generic export. See [storage controls](GENERIC_DATABASE_STORAGE.md).


## Phase 20 desktop settings and health

Desktop preferences hold allowlisted presentation values and optional local dataset identity only. No monitoring consent, paths to user inputs, connection strings or key material belong in this file. Diagnostic export omits check details and is new-file-only outside the checkout. Review the [diagnostic inventory](SYSTEM_HEALTH.md) before sharing. Generic retirement requires the library lease, explicit approval, current lineage, verified contents and an owned container. Protect local files from concurrent external writers. A filesystem and PostgreSQL removal cannot form a single atomic transaction.

## Phase 21 distribution review

See the [threat model](THREAT_MODEL.md) and [security assessment](SECURITY_AUDIT_FINAL.md) before selecting a distributable runtime. The current container image has unresolved scanner findings. Keep administrative credentials local. Treat uploaded spreadsheets, exports, journals and archived folders as separate trust boundaries. A failed inventory check requires inspection. Do not clear an unexpected file to force cleanup.
