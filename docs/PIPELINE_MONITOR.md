# Live Pipeline Monitor

Open DataRefine with `.\.venv\Scripts\python.exe -m datarefine gui` from the checkout and select **Pipeline Monitor**. The first visit checks status. It never starts a processing run automatically.

## Controls

| Action | Effect |
| --- | --- |
| Refresh Status | Check prerequisites, lock availability, identities, caches and the last successful publication. |
| System Doctor | Check Python, the virtual environment, pins, configuration, storage, source identity, Docker, PostgreSQL and roles. |
| Dry Run | Check prerequisites and compute the stage plan without processing. |
| Run Pipeline | Confirm acquisition, processing, possible database setup, loading and report publication. Reuse valid outputs. |
| Request cancellation | Send one cooperative request and allow the active stage to finish safely. |
| Previous results | Open aggregate history for up to 20 processing runs. |

**Ready** describes the last inspection or verified run. Check timestamps and refresh before acting. The lock check is a point-in-time observation. Doctor alone cannot attest to all report identities. A missing or mismatched source triggers a warning. Check availability and recorded checksums. Acquisition refuses to overwrite an existing CSV with changed identity. A missing source can require acquisition. Review Docker and role checks before troubleshooting PostgreSQL. A changed cleaning or audit identity after loading needs a reviewed replacement policy. There is no automatic retry, arbitrary command, reset or forced reprocessing control.

Expand any step to inspect its purpose, dependencies, validated output types, elapsed stage time, available row counts and recovery guidance. **Will validate**, **Would execute** and **Reuse eligible** are plan decisions. During execution a pending step can start and then complete, reuse a verified cache or fail. Downstream steps become blocked on failure. A cancellation marks the next unstarted stage cancelled and blocks the remainder. A request during final verification can stop before publication. A request arriving after this boundary can still end in success. Interrupted children without a valid terminal event leave uncertain work unconfirmed. Inspect status before retrying.

The progress bar counts completed and cached stages equally. It measures neither elapsed work nor an ETA. Active steps without a measured total have no within-stage percentage. The CSV validator and database checks supply counts on completion. The operation clock includes interpreter startup and shutdown. History measures engine time. Filter the log by stage, level or text. Pause freezes the visible log while processing continues. Copy uses sanitized, filtered plain text. Times are UTC.

## Execution protocol

The Qt coordinator in `gui/monitor.py` launches the current Python interpreter with `QProcess` in the application checkout. Arguments are a fixed list with safe-path mode, user site disabled, unbuffered output, `-m datarefine`, one supported operation and `--events`. The process receives the trusted checkout source directory as its Python path. It never receives user-supplied shell fragments. Raw stderr goes to the null device. The existing CLI text interface stays available without the flag.

`pipeline_events.py` supplies version 1 JSON Lines. Each line carries v, run (32 lower-case hexadecimal digits), seq (one-based), at (UTC), elapsed (monotonic seconds), kind, key, state, duration (stage seconds), rows and record. A zero rows field outside measured results is omitted in the view. A history event carries a validated aggregate record. Other records are null. Start precedes history, checks and plan or actual stage events. End must agree with transitions and exit code. Status, dry run and doctor have their own operation identity. The GUI derives all log messages from fixed codes and stage definitions. Unknown fields, duplicate keys, invalid measurements, out-of-order stages, mismatched identities, lines above 2,048 bytes and streams over 96 events are rejected. Exit codes are 0 for success, 1 for failure or blockers and 130 for confirmed cancellation.

The GUI rejects overlapping requests and keeps only 160 session messages with a truncation indicator. The pipeline OS lock serializes writers across CLI and GUI instances. Structured inspection takes the same lock while checking status. An abandoned file is harmless. Never delete a lock to recover. Existing PostgreSQL advisory locking and transaction boundaries still apply. Standalone stage scripts are outside the orchestrator lock.

The child listens for a single C byte on stdin. It checks the request between stages and before publishing the final result. Normal window closure waits for safe cleanup. A hung dependency can delay closure. No GUI kill or rollback of an already committed database load is attempted. With an existing successful manifest, previous managed reports and cache files are backed up under the lock and restored on controlled failure or cancellation. The success JSON is published last. The journal at `logs/monitor-history.json` is atomically replaced under the same lock. It retains compact results, stage states, source hash and timing, includes the earlier latest successful run where available and excludes row data. Older standalone failed-run files are not imported. History is best effort. Abrupt power loss, process death and disk failure can require manual verification. Files and PostgreSQL do not share a distributed transaction.

## Verified snapshot publication

A successful terminal record and matching normal exit trigger a run and source identity notification. A worker acquires the lock, validates the latest marker, prepares Overview, profiling, cleaning and shared business projections, then rechecks the marker. The GUI invalidates older response generations and publishes the bundle together. A failed bundle retains previous dashboard data with a warning. Explorer separately reloads its filtered first page with the existing analyst-only load checks. It can independently report a connection or validation error. Failed and cancelled operations issue no refresh notification.

The profiling stage checks `profile_distributions.json` against its embedded digest, raw and profile identities, statistical invariants, generator fingerprint and cached file hash. A matching legacy supplement can be adopted. If only the supplement is invalid, the pipeline regenerates it from the verified raw CSV and profile without rerunning the basic profiler. Final verification repeats the identity checks. Newly completed runs bind the supplement in the profile stage output manifest. Earlier successful manifests remain readable.

## Retail synchronization

Use the top-bar indicator to inspect the managed path, recent observation, pending work, strategy, generation and outcome. Confirm monitoring or a single check. Disabling drops queued requests. Cancellation is cooperative. Failed attempts retain the earlier verified view. The sync history is separate from the active generation's pipeline stages. External CLI results require explicit inspection. See [operation](REAL_TIME_SYNCHRONIZATION.md) and [recovery](SYNCHRONIZATION_RECOVERY.md).

See [GUI testing](GUI_TESTING.md#phase-16-observations) for timings, actual execution evidence and limits.
