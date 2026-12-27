# System Health

Open System Health for a quick inspection or use Verify integrity. Each result displays its UTC inspection time, duration and scope. Cached results remain visible during refresh. A check describes an observation at one time. External changes require refresh.

Quick inspection reuses the non-processing CLI prerequisite checks, including pinned packages, environment configuration, disk, Docker and Compose. It checks retail source sizes against dataset metadata and lists expected hashes. It probes the existing retail lock, inspects fixed inventories and queries database version, schema usage, role, read-only mode and size. The active retail analyst uses a five-second connect timeout. An isolated reader uses three seconds. Both have a 30-second query timeout. A successful connection alone does not prove all privileges. Run CLI doctor for the full infrastructure check.

Detailed inspection streams the original XLSX and CSV as bytes, checks SHA-256 against acquisition metadata, compares 40 allowlisted retail reports against the pipeline manifest and calls CLI status. It verifies managed generic files against the active generation manifest when applicable. Retail checks refer to the original checkout even when working with an isolated table. A matched checksum establishes identity relative to trusted local evidence. It cannot authenticate a malicious rewrite of all evidence. No repair or pipeline run is invoked.

The single background worker rejects overlapping requests and discards results for a changed dataset. The live strip uses existing Qt workers and watched paths. Optional psutil supplies process figures. CPU is parent process usage between samples, which can exceed 100% on multiple cores. A first reading needs a second sample. Child working sets include descendants. Their sum with parent RSS can double count shared pages. The chart holds at most 60 observations across visits. Sampling stops when hidden. Private memory is a separate Windows counter. Storage is rounded MiB from file lengths and database size. Report totals cover the fixed production inventory, excluding loose temporary files. Scratch usage is not measured.

Preview JSON freezes version information, OS family, profile type, boolean check results, watch flags, timestamps and current resource text. Check details, paths, names, identifiers, credentials and data rows stay out. Choose a new local JSON filename outside the checkout. Linked paths and overwrites are refused. There is no upload.

| Symptom | Recovery |
| --- | --- |
| Docker or database unavailable | Start Docker Desktop, check the intended service, then run doctor. Reopen a managed entry if needed. |
| Missing source or checksum mismatch | Stop processing. Compare metadata and trusted backups. Follow [workbook recovery](WORKBOOK_RECOVERY.md). |
| Invalid CSV or schema drift | Check encoding, delimiter, headers and selected roles. Review a fresh proposal separately. |
| Missing or damaged reports | Inspect status and last successful publication. Keep earlier results until verified recovery. |
| Lock held | Wait for the owner. Never delete the lock. |
| Low storage | Provide at least 2 GiB free. Review only eligible retired snapshots. |
| Failed sync or pending publication | Pause monitoring and review history. Follow the existing publication recovery workflow. |
| Preferences unreadable | Inspect the local file and confirm Restore defaults in Advanced. |
