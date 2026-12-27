# Phase 21 security assessment

**Historical Phase 21 assessment.** Production use and public executable or image distribution remain blocked. Source is available for review without security clearance. The later hosted Pillow finding supersedes the earlier dependency snapshot. See [current restrictions](RELEASE_READINESS.md). This is a defensive review of the existing local application, its trust boundaries and the tested workflows. It does not establish universal security. See [threat model](THREAT_MODEL.md) and [release gates](RELEASE_READINESS.md).

## Component inventory and release blocker

Docker Scout 1.28.0 indexed the local postgres:17.12-bookworm image and reported 218 matches across 31 vulnerable packages. Six critical, 61 high, 68 medium, 73 low and ten unspecified. Full per-finding identifiers, installed package URLs, ranges and available fixes are recorded in ignored logs/qa21/security.json and the original image.json SARIF. These are package matches. The review did not establish a route from a DataRefine user to each affected function.

| Critical matches | Affected component | Applicability and action |
| --- | --- | --- |
| CVE-2026-151129 and CVE-2026-151128 | Debian Perl 5.36.0-7+deb12u4 | Module loading. Scout supplied no Debian fix. No user-directed Perl invocation identified. Review entrypoint and maintenance use in a replacement image. |
| CVE-2026-78663 | Go stdlib 1.24.6 before 1.26.9 | HTTP/2 server functionality. No Go HTTP server specified by this application. Confirm binary use. |
| CVE-2026-39821 | Go stdlib 1.24.6 before 1.25.13 | Internationalized hostnames. Application database endpoints are loopback. Review the image tools separately. |
| CVE-2026-56857 | Go stdlib 1.24.6 before 1.26.9 | Windows-specific junction handling. The database image runs Linux. This platform condition limits applicability. |
| CVE-2025-68121 | Go stdlib 1.24.6 before 1.24.13 | TLS session configuration. No corresponding Go service configured by the project. |

High matches span Go, Kerberos, SQLite, glibc, OpenSSL, cryptsetup, zlib, Perl, PAM and shadow. Residual exposure of native and maintenance tools has not been cleared. Require a supported refreshed image or justified independent dispositions, a digest-specific rescan, disposable restore and regression verification before packaging. Keep current production storage intact. No replacement image, production migration or dependency upgrade was applied.

The installed-environment pip-audit scan assessed 143 distributions with zero reported advisories. The local editable DataRefine package was skipped. This excludes native and OS coverage. The inventory is in logs/qa21/packages.json. Python 3.14.4, Qt 6.12.1, Chromium 140.0.7339.264, Qt Chromium security patch version 157.0.8103.50 and Docker Engine 29.10.2 were observed. The separate [Qt security advisories](https://www.qt.io/security-advisories) and [WebEngine patch policy](https://doc.qt.io/qt-6/qtwebengine-overview.html) require native build review. No full Chromium backport mapping was established. The bundled ECharts 6.1.0 meets the [CVE-2026-45249 fix version](https://github.com/advisories/GHSA-fgmj-fm8m-jvvx). The [PostgreSQL 17 security matrix](https://www.postgresql.org/support/security/17/) and [Docker Engine notes](https://docs.docker.com/engine/release-notes/29/) are separate from the Debian image assessment.

## Static review and dispositions

Ruff security selection on src and scripts reported 13 findings. Bandit 1.9.4 in a separate tooling environment reported four medium and 19 low findings. Shared items below are grouped by code path, without new scanner suppression. Ordinary Ruff uses the project's configured rule set. Semgrep and Gitleaks were unavailable on PATH.

| Rules | Review disposition |
| --- | --- |
| S608 / B608 in catalog and reconciliation | False positives for untrusted SQL. Public table and field templates or static reconciliation fragments supply structure. Values and pagination parameters are bound. Generic columns use generated identifiers. |
| S603 / B603 and B404 | Low residual deployment risk. Benchmarks, orchestration, synchronization and Docker use argument arrays with a Python or resolved Docker executable. Trusted PATH, environment and install root remain necessary. Some helper calls capture entire output and the overall sync process has no universal deadline. |
| S101 / B101 | Informational. Eight GUI benchmark assertions are test expectations. Do not run the harness under optimized Python. |
| B106 | False positive. Empty non-analyst passwords remove unnecessary privileges from the generated read settings. |
| B310 | Low residual risk. Acquisition uses a constant HTTPS endpoint, timeout, byte caps and an approved archive member. Redirect handling and upstream provenance still require trust. No dataset download was needed. |
| B405 / B314 | Medium residual parser risk. XML inspection is restricted to archive relationships of at most 1 MiB after expansion limits and DTD/entity checks. External relationships and unsupported workbook content fail closed. Keep XML libraries patched. No claim of complete parser isolation. |

## Corrected application issues

* Medium. Literal XML matching missed alternative quotes, whitespace and encoded external relationship attributes. The relationship parser now validates normalized attributes and rejects malformed targets. This is a policy gap. No external fetch was established.
* Medium. Library recovery and archived removal could remove unexpected local files inside a managed tree. An ownership and inventory preflight now rejects unexpected members and shared files before removal. This cannot exclude a local writer racing the preflight.
* Low. CSV controls other than NUL could reach display surfaces. Reject unsupported C0 controls and DEL while preserving legitimate quoted newlines and tabs.
* Reliability. The out-of-order Explorer test observed one invalid retirement order in 30 invocations. Worker signals previously queued publication and also notified a separate observer. The publication callback could release a waiting worker before observer delivery. This is a plausible ordering mechanism. No stale page display was established. The controller now serializes observer delivery and version validation on the GUI thread. All 30 repeated trials then passed without increasing timeouts.

## Data and service checks

An allowlisted local scan compared Git-eligible bytes plus a diagnostic export with configured protected values, selected credential patterns, Windows user paths and all 5,942 application customer keys. No matches were returned. The scan is heuristic. It cannot identify every arbitrary customer number, OCR all screenshots or detect a value inside every compressed stream. Raw data, local evidence, database files and private settings remain ignored. Forced Git additions could override ignore rules. Review the exact publication inventory again before staging.

A synthetic private email was withheld from previews and absent from projected records, profiles, audit, chart and verified reader results. Exclusion does not anonymize a managed source. Detection uses sampled evidence and human review remains necessary. Generic dataset workers serialize requests, while retail readers check versions. The soak alternated a disposable table with retail. Simultaneous switching at every asynchronous boundary has not been exhaustively tested.

The isolated generic reader lacked schema creation and database CREATE/TEMP privileges. Five actual insert, update, delete, alter and create attempts were denied even with a read-write transaction requested. Production assessment used read-only analyst queries and permission fingerprints. Retail database setup tests, fixed search templates, statement timeouts, deterministic paging and generated schemas remain in place. Container creation binds to loopback. Ownership mismatch rejected removal. No broad prune was used.

Local chart resources are served from the bundled page with a restrictive CSP, URL checks, remote access disabled, JSON-encoded chart inputs and rich-text tooltips. Chart styling receives a fixed preference map. No new remote bridge was introduced. No packet capture or comprehensive browser assessment was performed. Exports use approved inventories, required confirmation or exclusive creation, and formula guards for text. See [verification](ACCESSIBILITY_VERIFICATION.md) for native workflows.

## Phase 21.1 image review

The running container binds PostgreSQL to 127.0.0.1 and runs without privileged mode. The server binary links glibc, OpenSSL, Kerberos, zlib and PAM. These packages require advisory-specific disposition. Other matches concern included tools or indirect use. Actual invocation of the affected functions remains unverified.

| Severity | Advisory | Installed package | Scanner fix | Exposure evidence |
| --- | --- | --- | --- | --- |
| CRITICAL | CVE-2026-151128 | perl@5.36.0-7+deb12u4 | not fixed | Image component, direct server linkage absent |
| CRITICAL | CVE-2026-151129 | perl@5.36.0-7+deb12u4 | not fixed | Image component, direct server linkage absent |
| CRITICAL | CVE-2025-68121 | stdlib@1.24.6 | 1.24.13 | Image component, direct server linkage absent |
| CRITICAL | CVE-2026-39821 | stdlib@1.24.6 | 1.25.13 | Image component, direct server linkage absent |
| CRITICAL | CVE-2026-56857 | stdlib@1.24.6 | 1.26.9 | Windows-specific condition, Linux container |
| CRITICAL | CVE-2026-78663 | stdlib@1.24.6 | 1.26.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-154195 | cryptsetup@2:2.6.1-4~deb12u2 | not fixed | Image component, direct server linkage absent |
| HIGH | CVE-2026-154197 | cryptsetup@2:2.6.1-4~deb12u2 | not fixed | Image component, direct server linkage absent |
| HIGH | CVE-2026-146837 | glibc@2.36-9+deb12u15 | not fixed | Database binary dependency |
| HIGH | CVE-2026-146838 | glibc@2.36-9+deb12u15 | not fixed | Database binary dependency |
| HIGH | CVE-2026-84243 | glibc@2.36-9+deb12u15 | not fixed | Database binary dependency |
| HIGH | CVE-2026-111423 | krb5@1.20.1-2+deb12u5 | not fixed | Database binary dependency |
| HIGH | CVE-2026-112314 | krb5@1.20.1-2+deb12u5 | not fixed | Database binary dependency |
| HIGH | CVE-2026-112320 | krb5@1.20.1-2+deb12u5 | not fixed | Database binary dependency |
| HIGH | CVE-2026-112321 | krb5@1.20.1-2+deb12u5 | not fixed | Database binary dependency |
| HIGH | CVE-2026-112322 | krb5@1.20.1-2+deb12u5 | not fixed | Database binary dependency |
| HIGH | CVE-2026-112323 | krb5@1.20.1-2+deb12u5 | not fixed | Database binary dependency |
| HIGH | CVE-2026-119079 | krb5@1.20.1-2+deb12u5 | not fixed | Database binary dependency |
| HIGH | CVE-2026-137717 | krb5@1.20.1-2+deb12u5 | not fixed | Database binary dependency |
| HIGH | CVE-2026-144713 | krb5@1.20.1-2+deb12u5 | not fixed | Database binary dependency |
| HIGH | CVE-2026-144714 | krb5@1.20.1-2+deb12u5 | not fixed | Database binary dependency |
| HIGH | CVE-2026-107493 | openssl@3.0.22-1~deb12u2 | not fixed | Database binary dependency |
| HIGH | CVE-2026-107496 | openssl@3.0.22-1~deb12u2 | not fixed | Database binary dependency |
| HIGH | CVE-2026-84786 | openssl@3.0.22-1~deb12u2 | not fixed | Database binary dependency |
| HIGH | CVE-2025-6020 | pam@1.5.2-6+deb12u2 | 1.5.2-6+deb12u3 | Database binary dependency |
| HIGH | CVE-2026-148636 | perl@5.36.0-7+deb12u4 | not fixed | Image component, direct server linkage absent |
| HIGH | CVE-2026-150246 | shadow@1:4.13+dfsg1-1+deb12u2 | 1:4.13.1+dfsg1-0+deb12u1 | Image component, direct server linkage absent |
| HIGH | CVE-2026-119373 | sqlite3@3.40.1-2+deb12u2 | not fixed | Image component, direct server linkage absent |
| HIGH | CVE-2026-119379 | sqlite3@3.40.1-2+deb12u2 | not fixed | Image component, direct server linkage absent |
| HIGH | CVE-2026-119586 | sqlite3@3.40.1-2+deb12u2 | not fixed | Image component, direct server linkage absent |
| HIGH | CVE-2026-154739 | sqlite3@3.40.1-2+deb12u2 | not fixed | Image component, direct server linkage absent |
| HIGH | CVE-2026-154740 | sqlite3@3.40.1-2+deb12u2 | not fixed | Image component, direct server linkage absent |
| HIGH | CVE-2026-76844 | zlib@1:1.2.13.dfsg-1 | not fixed | Database binary dependency |
| HIGH | CVE-2026-85091 | zlib@1:1.2.13.dfsg-1 | 1:1.2.13.dfsg-1+deb12u1 | Database binary dependency |
| HIGH | CVE-2025-58187 | stdlib@1.24.6 | 1.24.9 | Image component, direct server linkage absent |
| HIGH | CVE-2025-58188 | stdlib@1.24.6 | 1.24.8 | Image component, direct server linkage absent |
| HIGH | CVE-2025-61723 | stdlib@1.24.6 | 1.24.8 | Image component, direct server linkage absent |
| HIGH | CVE-2025-61725 | stdlib@1.24.6 | 1.24.8 | Image component, direct server linkage absent |
| HIGH | CVE-2025-61726 | stdlib@1.24.6 | 1.24.12 | Image component, direct server linkage absent |
| HIGH | CVE-2025-61729 | stdlib@1.24.6 | 1.24.11 | Image component, direct server linkage absent |
| HIGH | CVE-2026-25679 | stdlib@1.24.6 | 1.25.8 | Image component, direct server linkage absent |
| HIGH | CVE-2026-32280 | stdlib@1.24.6 | 1.25.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-32281 | stdlib@1.24.6 | 1.25.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-32283 | stdlib@1.24.6 | 1.25.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-33811 | stdlib@1.24.6 | 1.25.10 | Image component, direct server linkage absent |
| HIGH | CVE-2026-33814 | stdlib@1.24.6 | 1.25.10 | Image component, direct server linkage absent |
| HIGH | CVE-2026-33818 | stdlib@1.24.6 | 1.25.13 | Image component, direct server linkage absent |
| HIGH | CVE-2026-39820 | stdlib@1.24.6 | 1.25.10 | Image component, direct server linkage absent |
| HIGH | CVE-2026-39822 | stdlib@1.24.6 | 1.25.12 | Image component, direct server linkage absent |
| HIGH | CVE-2026-39836 | stdlib@1.24.6 | 1.25.10 | Image component, direct server linkage absent |
| HIGH | CVE-2026-42499 | stdlib@1.24.6 | 1.25.10 | Image component, direct server linkage absent |
| HIGH | CVE-2026-42504 | stdlib@1.24.6 | 1.25.11 | Image component, direct server linkage absent |
| HIGH | CVE-2026-56853 | stdlib@1.24.6 | 1.25.13 | Image component, direct server linkage absent |
| HIGH | CVE-2026-56859 | stdlib@1.24.6 | 1.25.13 | Image component, direct server linkage absent |
| HIGH | CVE-2026-56862 | stdlib@1.24.6 | 1.25.13 | Image component, direct server linkage absent |
| HIGH | CVE-2026-56866 | stdlib@1.24.6 | 1.26.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-78659 | stdlib@1.24.6 | 1.26.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-78660 | stdlib@1.24.6 | 1.26.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-78667 | stdlib@1.24.6 | 1.26.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-78669 | stdlib@1.24.6 | 1.26.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-94439 | stdlib@1.24.6 | 1.26.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-94440 | stdlib@1.24.6 | 1.26.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-97031 | stdlib@1.24.6 | 1.26.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-97032 | stdlib@1.24.6 | 1.26.9 | Image component, direct server linkage absent |
| HIGH | CVE-2026-97044 | stdlib@1.24.6 | 1.26.12 | Image component, direct server linkage absent |
| HIGH | CVE-2026-97047 | stdlib@1.24.6 | 1.26.12 | Image component, direct server linkage absent |
| HIGH | CVE-2026-97048 | stdlib@1.24.6 | 1.26.12 | Image component, direct server linkage absent |


An isolated Linux AMD64 run of the 17-bookworm candidate at sha256:c971265bf9c7e0a53d124a8d1d08ec8ced4d51476eba8ae119301a925f8b83f5 reported PostgreSQL 17.12. Its filesystem layers differ from production. Scout indexed 227 packages and reported 6 critical and 56 high matches across seven packages. Distribution remains blocked. Production retained its original image.


## Phase 21.1 Docker checkpoint · 27 December 2026

**BLOCKED.** [Advisory comparison and exact image references](DOCKER_SECURITY_CHECKPOINT.md). The hardened Alpine candidate passed an isolated PostgreSQL 17.12 TCP probe. ICU disposition, locale parity and persistent storage remain open. Production was unchanged.
