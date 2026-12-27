# Versioned retail publications

The logical dataset is retail-inbox within a single authorized workspace. A random 128-bit attempt ID names the private directory. SHA-256 identifies the exact captured bytes, regardless of name or modification time. The journal binds the preceding digest, current digest, shared cleaning/profiling/SQL policy fingerprint, row count, UTC start/end, pipeline run, load run, signed decimal amount and run-manifest digest. Attempt ID becomes generation ID only on successful publication. A failure can have fewer fields. The bounded history is operational provenance, not a permanent archive.

## Planner

A matching source and policy fingerprint triggers complete evidence verification with no new ETL. The fingerprint covers the standard pipeline code paths, migrations, distribution code, currency and input contract with fixed retail defaults. Environment changes outside those paths are not comprehensively fingerprinted. Each workspace has its own stable customer HMAC key. Loss or mismatch with the previous environment blocks processing.

The parser compares ordered logical fields including embedded newlines and duplicate multiplicity. Strict prefix equality proves how many trailing rows were added. Other changes use temporary SQLite counts of serialized row digests. Equal multisets with changed order indicate reorder. A surviving subsequence indicates deletions. Disjoint populations indicate replacement. Equal-length changed populations are substitutions or edits, without evidence to distinguish them. Other combinations are mixed. Changes to quoting, encoding or configuration alone can trigger a conservative rebuild. Invoice and stock code together are not unique. No modified-row total is inferred from them.

Line IDs depend on the complete source digest and source row position. Even an append can change every line ID. Global duplicate flags, description mappings, invoice consistency, quartiles, RFM cutoffs, rankings and contribution denominators require reevaluation. Every changed source therefore gets a new complete database and all downstream artifacts. No append-only SQL mutation, conversion of GBP or incremental row transformation is enabled.

## Visibility and retention

1. Record pending before capture. Provision an unused loopback Compose project and volume with independent credentials. Reuse the existing migrations and transaction loader. Only the restricted analyst serves the GUI.
2. Verify expected stage hashes, supplement, source and processed identities, actual transaction population and signed sum, reconciliation, inventory, dashboard models and unchanged run manifest.
3. Flush and replace state.json on the same filesystem with one new active pointer, previous pointer and bounded history. This is the visibility boundary. PostgreSQL commits earlier in its isolated instance. There is no distributed transaction.
4. Switch GUI provider roots and invalidate old request tokens in one event turn. Refresh table queries and report inventory. Views retain valid controls where possible. Record pages and report selections reset. Chart rendering finishes asynchronously.
5. Keep active and previous, plus at most one pending or retired workspace during normal operation. Reclaim unreachable resources at the next attempt under the workspace lease and pipeline lock. An ownership or cleanup failure blocks further allocation. The disposable demonstration separately withdraws its own pointers after shutdown.

A 4 GiB free-space check on the local workspace is a minimum guard. Observed completed folders were about 61.25 MB for 26,685 rows and 468,728,324 bytes at full scale. Budget separately for the inbox, simultaneous copies, temporary multiset and ETL files, PostgreSQL volumes, WAL and Docker virtual disk. These figures exclude peak storage and container memory. See [recovery](SYNCHRONIZATION_RECOVERY.md).

## Generic tables in Phase 19

[Generic datasets](DATASET_LIBRARY.md) have independent IDs, source hashes, confirmed schema fingerprints, active and prior generation pointers. Each generation maps to a private schema and a complete report inventory. Its one-based lineage values apply within that snapshot. They are not business keys across edits.
