# Phase 21.1 · PostgreSQL image decision · 27 December 2026

**BLOCKED for distribution. Recommend isolated compatibility validation of Docker Hardened PostgreSQL 17 Alpine 3.23.** No production replacement is approved. This checkpoint supersedes the earlier image shortlist only.

## Candidate evidence

Linux AMD64 manifest digests below identify tested builds. Docker Scout 1.28.0. The first two rows reuse the December 21–22 assessments. The Bookworm tag still resolves to that candidate. Other rows use the December 27 advisory feed. Every tested server binary reported 17.12. Results are package matches, subject to distribution coverage, bundled code and advisory changes.

| Image | Critical / high matches | Evidence that changes the decision |
| --- | ---: | --- |
| Production 17.12-bookworm | 6 / 61 | Original assessment retained. |
| Official 17-bookworm refresh | 6 / 56 | PAM and zlib fixes verified below. All six critical matches persist. |
| Official 17-trixie | 6 / 38 | Both Perl and all four critical Go matches persist. Four high Kerberos matches include a new KDB advisory. |
| Official 17-alpine | 4 / 33 | Perl matches absent. Go 1.24.6 still accounts for all 37 priority matches. |
| Docker Hardened 17-debian13 | 0 / 7 | Four distinct high advisories. libxml2 and ICU link to the server. Debian is the closer locale candidate. |
| Docker Hardened 17-alpine3.23 | 0 / 0 | Scout found no advisories in the attested 67-package inventory. ICU applicability, data persistence and locale parity remain open. |

### Critical findings first

* CVE-2026-151128 and CVE-2026-151129 concern Perl Module::Load before 0.40, including module-name handling and path restrictions. The official Trixie Perl update to 5.40.1-6+deb13u1 still matches. Neither hardened SBOM lists Perl. No Perl executable was found on the hardened Alpine PATH.
* CVE-2025-68121 concerns [Go TLS session resumption with changing trust configuration](https://pkg.go.dev/vuln/GO-2026-4337). The 1.24 branch fix starts at 1.24.13. Official candidates retain stdlib 1.24.6. CVE-2026-39821 concerns hostname handling, CVE-2026-78663 HTTP/2 and CVE-2026-56857 Windows junctions. The last has a platform mismatch on Linux. No application Go server was identified. Neither hardened inventory reports the affected Go standard library. Unlisted embedded components cannot be ruled out.

### High findings by exposure

1. The refreshed Bookworm libpam0g 1.5.2-6+deb12u3 and zlib1g 1:1.2.13.dfsg-1+deb12u1 reach the original scanner fixes for [CVE-2025-6020](https://security-tracker.debian.org/tracker/CVE-2025-6020) and CVE-2026-85091. These concern pam_namespace and failed compressed writes. Linking alone does not establish use. CVE-2026-76844 remains flagged. All three glibc, three OpenSSL and ten Kerberos high matches remain in this refresh.
2. Trixie retains CVE-2026-137717, -144713 and -144714 and adds CVE-2026-144715. Several require a KDC, realm interaction or KDB administration. DataRefine runs no KDC. Hardened Alpine contains krb5 1.22.5-r0, past the cited 1.22.4 boundary for these four. It uses musl, libssl3 3.5.10-r2 and zlib 1.4-r0. No blanket backport conclusion follows from cross-distribution version differences.
3. Hardened Debian reports [CVE-2026-6653](https://security-tracker.debian.org/tracker/CVE-2026-6653) in the libxml2 build based on 2.9.14. The parser issue involves crafted XML. Hardened Alpine links libxml2 2.13.9-r6 beyond the scanner's described range. Debian also reports local ACL pathname races CVE-2026-54369 and -54370 on both source and binary packages. Its loader list did not show libacl for postgres. Restrict local writes and privileged helpers.
4. **Open cross-distribution question.** Scout flagged CVE-2026-137326 for hardened Debian ICU 76.1. Its advisory describes an X11 compound-text converter issue requiring a particular converter and cloning or substitution operations. Hardened Alpine links ICU 76.1-r1 too. The Alpine feed returned no match. No independent confirmation of a backport or applicable vendor exemption was obtained. The SQL files showed no explicit XML parsing, conversion or COLLATE calls. This cannot exclude internal use. Obtain an Alpine-specific fix or vendor disposition and validate the actual call path before accepting this risk. No new high finding is asserted solely from the version string.

Other advisory descriptions and fix boundaries above come from the saved Scout SARIF. The private JSON records every original priority match, candidate packages, fixes, unmatched IDs and new findings. Missing matches do not prove remediation.

## Compatibility and containment

Both hardened images started as UID 70 with isolated temporary storage, no published ports, no host mounts, a read-only root filesystem and all capabilities dropped. The first local SQL probe failed after readiness. A follow-up with authenticated loopback TCP and a catalog query returned server_version_num 170012 for both. The original failure was not diagnosed. No existing data was mounted.

* Both default to /var/lib/postgresql/17/data. Compose currently mounts /var/lib/postgresql/data. A direct tag swap risks leaving data outside the intended volume. Verify new volume ownership, persistence across recreation, shell-based health checks and role setup. Also review the separate image references in src/datarefine/tabular/storage.py and scripts/benchmark_isolated.py. No configuration was changed.
* Production uses libc en_US.utf8. Isolated Debian used en_US.UTF-8 and Alpine used C. Validate ordering, uniqueness and keyset pagination on restored data. Use a fresh volume and logical restore with rollback rehearsal. Never attach the live volume to an alternate image. Follow [PostgreSQL collation guidance](https://www.postgresql.org/docs/17/sql-altercollation.html). Check extensions and client tools, including why the Alpine inventory also lists a PostgreSQL 18 package despite the verified 17 server.
* Maintain loopback binding, restricted roles, trusted Docker access and no untrusted local helpers. Avoid arbitrary XML and charset input. Keep production unchanged until approval. If Alpine parity fails, reassess a patched hardened Debian digest or a separately managed PostgreSQL 17 service with provider patch evidence and equivalent access restrictions. External hosting requires reviewing the local-only architecture.
* Before deployment, rescan the chosen digest, resolve ICU and any newly applicable findings, and verify restore, migrations, permissions, persistence and reconciliation in isolation. These checks remain pending. No benchmark, synchronization, pipeline or Phase 22 work was performed in this checkpoint.

## Exact image references

* production — `docker.io/library/postgres@sha256:d37cf83f425854e3332fe14def56d7f1562ee512fe7b7888b9754e3b62d32a85`
* bookworm — `docker.io/library/postgres@sha256:c971265bf9c7e0a53d124a8d1d08ec8ced4d51476eba8ae119301a925f8b83f5`
* trixie — `docker.io/library/postgres@sha256:6114b760ee2297b648beb51c25a7beb32c5096e4a7c20d9f74191a58f6206934`
* alpine — `docker.io/library/postgres@sha256:a14efa697bb582f59212a4f2005ba9429e8d5d1211c0473420c5355b81413006`
* dhi — `dhi.io/postgres@sha256:c1795a73bf35f6a39c4aee3a6f2f5f3016c52869b22601c7ecf292f263db7dab`
* min — `dhi.io/postgres@sha256:23059d1eb1134eec44ed49cac6fb02d1a7455095792950f77bd3f55bc78459a0`

The production reference identifies the running image. The dhi and min labels denote hardened Debian and Alpine respectively. Private evidence is in logs/qa21/checkpoint211-docker-dec27.json and dec27-* alongside the original reports.


## Final isolated compatibility verification · 27 December 2026

**PASS WITH LIMITATIONS for the small isolated workload. Production cutover and distribution remain BLOCKED.** This supersedes the prior startup-only evidence. No production container, volume, role, schema or dataset was changed.

### Identity and scope

The 17-alpine3.23 tag resolved again to the tested Linux AMD64 manifest. Pin this reference for a future approved configuration, with platform linux/amd64. Do not substitute a moving tag or apply this digest to other platforms.

```text
dhi.io/postgres@sha256:23059d1eb1134eec44ed49cac6fb02d1a7455095792950f77bd3f55bc78459a0
```

The running candidate image ID matched the digest. PostgreSQL reported 17.12. The original production image ID and start time were identical before and after, with healthy status. Production comparison used only read-only analyst queries on catalog metadata and supplied constants. The new instances used generated passwords, loopback-only ephemeral ports, separate labelled volumes, dropped capabilities and a read-only root. No project data directory was mounted. All compatibility containers and volumes were removed after checking ownership.

### ICU decision

Treat the library as potentially affected. [CVE-2026-137326](https://bugzilla.redhat.com/show_bug.cgi?id=2584646) describes an ICU4C converter cloning defect through 79.1. The installed ICU packages are 76.1-r1. The [Alpine 3.23 recipe](https://github.com/alpinelinux/aports/blob/3.23-stable/main/icu/APKBUILD) lists no corresponding patch and the [security database](https://secdb.alpinelinux.org/v3.23/main.json) had no such ICU fix entry. The attested package scan returned zero matches. These observations cannot establish a backport.

The actual libicuuc contains x11-compound-text and the converter cloning and substitution symbols. The server links ICU. Its strings showed ucnv_open and UTF conversion functions, with no direct clone, safeClone or setSubstString match. [PostgreSQL 17.12 locale code](https://github.com/postgres/postgres/blob/REL_17_12/src/backend/utils/adt/pg_locale.c) derives the converter from database encoding. The reviewed SQL and fixed application interfaces expose no arbitrary ICU converter selection or cloning operation. No triggering route was identified in the tested workflows. String inspection cannot exclude indirect calls, extensions or future changes. Retain the restriction on extensions and arbitrary SQL. Require a vendor fix, documented backport, or reviewed non-applicability decision before release.

### Storage, access and query results

* The named volume at /var/lib/postgresql/17/data initialized as 70:70 mode 0700. The original Compose path /var/lib/postgresql/data would miss it. The runtime used temporary writable /tmp and /var/run/postgresql, the latter owned by UID 70. Existing records, grants and all migration checksums survived restart and removal followed by recreation on the same volume in both trials. This does not establish power-loss recovery.
* The first initialization contained trust and SCRAM rules. Wrong passwords from the Windows host were denied. For fresh storage set POSTGRES_INITDB_ARGS to `--auth-local=scram-sha-256 --auth-host=scram-sha-256`. A second fresh run returned SCRAM for all seven HBA entries. Initializer settings do not rewrite an existing cluster. Require a separate authenticated readiness check in addition to pg_isready.
* Existing role provisioning and migrations 001–005 passed. Reapplication skipped all five. Bootstrap, migration owner, writer and analyst connected with correct credentials and rejected wrong ones. The project verifier passed ownership, membership and privilege checks. The writer staged and loaded data but could not delete. Analyst insert and temporary table creation were denied. The two-invoice join returned three lines and GBP 6.750 including a cancellation.
* All 14 index definitions matched. A diagnostic forced an index plan on the tiny products table and verified products_pkey ordering. Three-row keyset pages returned all 14 synthetic keys exactly once under the candidate order. No throughput conclusion follows.
* Production LC_COLLATE and LC_CTYPE were en_US.utf8. The candidate returned C and C.UTF-8 respectively. Production sorted a before A, the candidate A before a. Lowercase grouping, signed decimal aggregation and explicit COLLATE "C" sorting agreed on the shared fixtures. Explicit C is a change to production defaults. Decide which ordering to preserve before cutover, validate text comparisons, uniqueness and pagination against that policy, and rebuild affected indexes on restore. If exact libc equivalence is required, reconsider a patched glibc image. See [PostgreSQL collation guidance](https://www.postgresql.org/docs/17/sql-altercollation.html).

### Distribution and recovery plan

[Docker Community access](https://docs.docker.com/subscription-billing/plans/dhi/) permits direct pulls. Docker describes [the catalog](https://www.docker.com/products/hardened-images/) as Apache 2.0. Prefer a digest reference and end-user pull. If redistributing image bytes, include the [Apache license and required notices](https://www.apache.org/licenses/LICENSE-2.0), mark changed files, retain applicable notices including the [PostgreSQL license](https://www.postgresql.org/about/licence/), and review the component inventory for source and other obligations. The application MIT license does not cover all image contents. Registry availability today is no future availability guarantee. No image redistribution was performed.

Only after separate approval:

1. Record the current image digest, roles, extensions, configuration, HBA, locale, load identity, exact amounts and table fingerprints. Schedule a write freeze and disable automated writers. Create a matching PostgreSQL 17 custom-format logical dump and protected globals export without role passwords. Back up secrets separately. Encrypt, checksum and verify the archive, keep an independent copy and retain the original volume intact.
2. Restore into a new, isolated volume with the agreed locale and strict authentication. Recreate reviewed owners and grants, restore with error-stop and verify the ledger before applying pending migrations. Rebuild affected indexes and analyze. Validate authentication, ordering, pagination, representative reports and exact counts and amounts. Require separate authorization for any larger rehearsal. The small tests did not execute a production backup or restore.
3. Keep writes frozen during cutover checks. On failure stop candidate access, revert endpoint and configuration to the preserved original image and volume, then verify identity and reconciliation before reopening writes. If new writes occurred, freeze both sides and preserve and reconcile deltas before switching. Never mount one data directory in two running servers.

Private evidence under logs/qa21 includes compat211.json (default), compat211-strict.json, compat211.py (strict probe), dec27-min.json and dec27-min-packages.txt.


## Final ICU and collation decision · 27 December 2026

**Hardened Debian passes the focused compatibility comparison with limitations. Release and production migration remain BLOCKED.** This supersedes the Alpine recommendation. The one recommended deployment target, conditional on security clearance, is Docker Hardened PostgreSQL 17 Debian 13 on Linux AMD64.

```text
dhi.io/postgres@sha256:c1795a73bf35f6a39c4aee3a6f2f5f3016c52869b22601c7ecf292f263db7dab
```

### ICU disposition

[Debian](https://security-tracker.debian.org/tracker/CVE-2026-137326) identifies ICU 76.1-4 in Trixie as vulnerable. [Red Hat](https://bugzilla.redhat.com/show_bug.cgi?id=2584646) describes affected ICU4C through 79.1. [Unicode ICU-23572](https://github.com/unicode-org/icu/commit/589ae9b8ee24409c0658d46c892830c5c2c89c52) implements safe cloning for X11 compound text. Require a vendor-confirmed backport or equivalent fix for definitive remediation. Debian's downstream 76.1-4+deb13u0+dhi3 still has a Scout match. Alpine 76.1-r1 has no confirmed backport despite the earlier zero-match scan. Treat both as potentially affected.

**Application path mitigated within a restricted configuration.** The issue involves selection of the X11 compound-text converter and cloning or substitution-string handling. Both libraries contain the converter and related API symbols. Both server binaries reference ucnv_open, ucnv_toUChars and ucnv_fromUChars. Neither showed a direct clone, safeClone or setSubstString reference. PostgreSQL 17.12 [selects its converter from database encoding](https://github.com/postgres/postgres/blob/REL_17_12/src/backend/utils/adt/pg_locale.c), with [PG_UTF8 mapped to UTF-8](https://github.com/postgres/postgres/blob/REL_17_12/src/common/encnames.c). The isolated server and client sessions reported UTF8. The reviewed Python and SQL paths provide no user-selected ICU converter or cloning API. Explorer uses bound search text, lower and strpos. No triggering path was identified. Symbol inspection cannot exclude indirect library calls. A libc default alone does not disable ICU.

Keep UTF8, a libc database default, fixed SQL and restricted roles. Prohibit arbitrary extension loading, user-directed charset selection and unreviewed native routines. Reassess with any encoding, extension, image or query-interface change. This is an exposure mitigation pending explicit risk acceptance or patch verification. The Debian image's previously documented libxml2 and ACL findings also require independent disposition. A patched rebuild must receive a new digest and review.

### Isolated results

Used network-disabled temporary containers with memory-backed storage, including a reference instance of the unchanged original Bookworm digest with recorded libc en_US.utf8 settings. No production connection. PostgreSQL 17.12, 41 synthetic text rows with duplicate keys, accents, case, punctuation and mixed digits. Each test traversed indexed four-row keyset pages in both directions with an ID tie-breaker. Every traversal matched its own full sort. The table shows differences from the reference, with text rows counted once for any change in case mapping, search, equality or range results.

| Configuration | Changed positions in each direction | Changed text rows |
| --- | ---: | ---: |
| Alpine default | 39 | 23 |
| Alpine libc en_US.utf8 | 39 | 23 |
| Alpine ICU en-US | 5 | 3 |
| Debian default en_US.UTF-8 | 0 | 0 |
| Debian libc en_US.utf8 | 0 | 0 |

Alpine accepted the locale name but did not preserve behavior. Its ICU variant also changed lowercase grouping. Explicit C ordering matched across all builds but changes the reference semantics. Four synthetic sales, cancellation and zero-price lines yielded identical grouped counts, rounded averages and exact signed sum GBP 6.750 everywhere. These results do not prove equivalence across Unicode or all data. See ignored logs/qa21/locale211.py, locale211-{reference,alpine,debian}.json and locale211-differences.json.

### Required deployment conditions

Use a fresh volume at /var/lib/postgresql/17/data, UID 70, private permissions, writable PostgreSQL socket directory and temporary space. Restrict network exposure to loopback and use SCRAM for host and local access. Initialize with UTF8 and libc en_US.utf8 for both LC_COLLATE and LC_CTYPE. Verify actual settings, grants and authenticated readiness after startup. The Debian locale tests used a fresh database from template0. Earlier Alpine role, persistence and migration tests do not certify Debian.

The reference libc version was 2.36 and Debian reported 2.41. Use the earlier backup and rollback plan with a separately approved logical restore and fresh indexes. Check uniqueness, ordering, keyset boundaries, totals and permissions before cutover. Invalidate old cursors. [PostgreSQL advises rebuilding affected objects before refreshing collation metadata](https://www.postgresql.org/docs/17/sql-altercollation.html). Keep original storage intact. No production migration or packaging approval is implied.
