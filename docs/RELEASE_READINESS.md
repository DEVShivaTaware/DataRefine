# Release readiness

| Use | Current status |
| --- | --- |
| Portfolio and technical review | Source is publicly accessible without security clearance. |
| Local learning and development | Use trusted inputs in isolation. The local Windows build contains Pillow 13.0.0. |
| Production | Blocked pending dependency, image, restore and reliability verification. No migration approved. |
| Public executable or Docker image distribution | Blocked. Native dependency and redistribution reviews remain open. |

The [main workflow](https://github.com/DEVShivaTaware/DataRefine/actions/runs/52137872125) failed only the dependency audit. The [image review](DOCKER_SECURITY_CHECKPOINT.md) leaves ICU, libxml2 and ACL unresolved. The [stability trial](MEMORY_STABILITY.md) stopped short of an hour. Initial million-row publication and append detection did not verify completed post-edit synchronization.

## Historical Phase 21 decision and Phase 22 exception

**BLOCKED for public release.** Phase 22 was explicitly approved for a [local development build](WINDOWS_BUILD.md) and targeted verification only. ICU, libxml2 and ACL findings remain open. The historical Phase 21 decision below predates this local exception. No production migration or public distribution is approved.

## Phase 23.1 hosted dependency blocker

The initial hosted OSV audit flagged Pillow 13.0.0 for CVE-2026-137940. The [Pillow advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) identifies 13.1.0 as the fix. [PyPI](https://pypi.org/project/pillow/) listed 13.0.0 as the latest release at review. The affected ImageMath integer division and modulo operations can crash a process. No direct ImageMath usage was found in project Python code. Transitive exposure remains unverified.

Keep the audit blocking. Once a compatible patched wheel is published, update the dependency constraints, verify rendering and export compatibility, and rebuild any affected frozen distribution before release. The earlier clean dependency result below is historical. All existing release restrictions remain in effect.

## Historical decision record (Phase 21)

| Gate | Evidence and disposition |
| --- | --- |
| Distribution security | Docker Scout matched 6 critical and 61 high findings in the existing PostgreSQL image. Some packages have limited apparent reachability. Complete disposition or replace and rescan the image in isolation. These matches alone do not establish application exploitability. |
| Application review | Fixed CSV control handling, workbook relationship validation and unsafe cleanup of unexpected inventory. No confirmed critical or high application defect identified in the reviewed workflows. Retain parser, hostile local writer and native dependency caveats. |
| Dependencies | pip-audit found no advisory among 143 assessed packages. The editable local distribution was skipped. No project dependencies changed. Bandit ran separately in ignored tooling storage. |
| Secrets and privacy | Local byte scan, synthetic sensitive fields and generation-specific reads covered selected exposure paths. Raw and managed copies remain private. No broad assurance for arbitrary free text or compressed exports. |
| Isolation | Two temporary PostgreSQL-backed datasets had distinct records, charts and generations. Schema drift preserved the last good state. Wrong cleanup tokens and unapproved removal failed. Five actual prohibited reader operations were denied. |
| Failure recovery | Ten abrupt generic process exits recovered one coherent generation each. Low disk and changing input tests preserved the source. Forced retail process exits at all boundaries, power loss and device failure remain unverified. |
| Concurrency | Explorer delivery ordered on GUI thread, lock contention and watcher shutdown tested. Earlier ordering failure observed once in 30 trials. No recurrence in 30 repeated trials. This does not rule out every race. |
| Automated regressions | Baseline 378 passed, one failure and two skips. Final 424 passed, zero failed, two host symlink skips. Statement coverage 85.68%, branch coverage 71.56%. |
| Accessibility | Native dialogs, focus and layouts exercised. Multi-monitor DPI, live Windows scheme changes and screen reader walkthrough remain open. |
| Runtime prerequisites | Windows launcher still depends on the checkout. Packaged worker dispatch, writable resource separation, licensing, signing and native dependency bundling remain unverified. |

## Evidence map

* [Threat model](THREAT_MODEL.md) and [security assessment](SECURITY_AUDIT_FINAL.md) cover trust boundaries, scanner results, accepted residual risk, database, Docker, WebEngine and privacy.
* [Testing](TESTING.md), [GUI tests](GUI_TESTING.md) and [accessibility](ACCESSIBILITY_VERIFICATION.md) cover methods, native workflows and exclusions.
* [Recovery](SYNCHRONIZATION_RECOVERY.md) and [workbook investigation](WORKBOOK_RECOVERY.md) separate reproduced failures from inferred causes.
* [Performance](PERFORMANCE_BENCHMARKS.md) and [memory](MEMORY_STABILITY.md) cover timing, resource envelopes and regression checks.
* [Packaging requirements](PACKAGING_REQUIREMENTS.md) identify external services, resources and migration work.
* Open logs/qa21/index.html locally for native captures and plots. The private directory also contains security.json, benchmarks.json, final.json, raw scanner output and trial traces. Keep this material out of publication.

## Change inventory

The project started with untracked files. This list records deliberate changes. It is independent of the untracked Git inventory.

* Modified Python modules under src/datarefine include gui/explorer.py, gui/health.py, gui/tables.py, tabular/source.py and tabular/library.py.
* Modified QML files include HealthPage.qml, MonitorPage.qml, SettingsPage.qml, TablesPage.qml, SyncPanel.qml and TopBar.qml. They separate measurement updates and improve confirmation behavior and keyboard focus.
* Added tests/test_release_qa.py, tests/test_publication_qa.py and tests/gui/test_monitor_boundary.py. Updated tests/gui/test_preferences.py.
* Added THREAT_MODEL.md, SECURITY_AUDIT_FINAL.md, PERFORMANCE_BENCHMARKS.md, MEMORY_STABILITY.md, RELEASE_READINESS.md, ACCESSIBILITY_VERIFICATION.md and PACKAGING_REQUIREMENTS.md under docs.
* Updated README.md, PROJECT_PLAN.md and the existing security, testing, GUI testing, GUI optimization, synchronization recovery and workbook recovery documents.
* Local QA harnesses and captured evidence remain under ignored logs. No runtime lock file, installation requirement, migration, production report or dataset was intentionally changed.

## Final verification on 22 December 2026

* **Passed** — Ruff, pip check, compilation, doctor and status. Reused the completed suite. No desktop session or processing run was restarted after the interruption.
* **Passed** — The isolated cold run took 860.751 s and reuse took 25.653 s. The 30-minute processing target was met. Generic cases covered 100 to 199,999 rows and 80 columns within the joint limits.
* **Incomplete** — The desktop test reached 41 min 19 s of complete steady circuits, 1,378 navigations and 27 generic updates. The hour and final shutdown remain open. Child private and Python allocation growth warrant further observation.
* **Incomplete** — The monitored copy published its baseline in 980.189 s and detected a synthetic append in about 26 ms. Cancellation during cleaning prevented final publication. The post-edit assertion failed. Review graphics-context loss and cancellation behavior before relying on unattended refresh.
* **Preserved** — The workbook passed ZIP CRC and matched bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980. Raw and processed CSVs, five ordered PostgreSQL table digests, load identity, schema column signature, analyst permissions and the report tree matched the saved interim inventory. All 40 declared report hashes reconciled. The database retained 1,067,371 transactions totaling £19,287,250.568, an exact £0.000 difference from the reference. The analyst could select the five application tables with no write grants and could neither read nor write the migration ledger. The healthy production container remained in place.
* **Evidence limits** — Earlier preservation checks matched the original baseline. The in-memory baseline did not survive session interruption. The final 71-file check used the saved interim fingerprints and unchanged file timestamps, including the migration files, profiling supplement, MIT license, third-party notices, launcher and shortcut. The interim inventory omitted the held pipeline lock. Its content was verified separately after release. No historical report or source was repaired.
* **Before packaging** — Resolve the image findings, verify native dependency status, complete the outstanding stability and edited synchronization trials with approval, and review accessibility and deployment prerequisites. Do not infer packaging approval from this assessment.


An isolated Linux AMD64 run of the 17-bookworm candidate at sha256:c971265bf9c7e0a53d124a8d1d08ec8ced4d51476eba8ae119301a925f8b83f5 reported PostgreSQL 17.12. Its filesystem layers differ from production. Scout indexed 227 packages and reported 6 critical and 56 high matches across seven packages. Distribution remains blocked. Production retained its original image.
## Phase 21.1 checkpoint 2 — WebEngine graphics context

The original sync trace recorded D3D shared-image and raster context errors after baseline publication. The process continued reporting stages for several minutes and reached Cancelled. The harness subsequently failed its Updated assertion. The original trace contains no post-warning chart readback, so persistence, content accuracy and renderer recovery during that incident remain undetermined.

A targeted native run loaded copied aggregate reports, switched from Overview to Pipeline Monitor, applied an in-memory edited chart payload and returned to Overview. Gross and net series matched the expected monthly inputs before and after. Cropped native captures contained 70,201 and 37,691 chart-colored pixels. The app completed the run without a context-loss message. This verifies visible updated series in the exercised workflow. The original graphics fault did not recur, so graphics recovery remains open. The first capture attempt failed because the diagnostic harness lacked the Qt Quick type import. Correcting the harness enabled native capture. Application source and graphics settings required no change.

Overview and Business GUI regression tests passed 25 of 25 in 21.18 seconds. Private evidence is in logs/qa21/checkpoint2.txt and checkpoint2-before.png and checkpoint2-after.png. This trial used an in-memory refresh and excluded database synchronization.

Phase 21.1 checkpoint 3 rates the observed desktop workload **PASS WITH LIMITATIONS**. Comparable circuit medians show lower late-run parent memory and stable child working sets, with upward trends in child private bytes and traced Python allocations. The hour and shutdown remain unverified. See [the stability study](MEMORY_STABILITY.md).


## Phase 21.1 Docker checkpoint · 27 December 2026

**BLOCKED.** [Advisory comparison and exact image references](DOCKER_SECURITY_CHECKPOINT.md). The hardened Alpine candidate passed an isolated PostgreSQL 17.12 TCP probe. ICU disposition, locale parity and persistent storage remain open. Production was unchanged.


## Phase 21.1 final isolated compatibility decision

**PASS WITH LIMITATIONS for the small database. Production migration and release remain BLOCKED.** The pinned hardened Alpine 17.12 image passed five migrations, role checks, strict SCRAM initialization, restart and volume reuse. All 14 index definitions matched. Default text order differed and ICU 76.1-r1 lacks verified remediation for CVE-2026-137326. Require a reviewed ICU disposition, agreed collation and separately approved restoration rehearsal. Use the candidate storage path and explicit authentication settings in the [Docker checkpoint](DOCKER_SECURITY_CHECKPOINT.md#final-isolated-compatibility-verification--27-december-2026). No Phase 22 work or production changes.


## Final ICU and collation decision · 27 December 2026

**Hardened Debian passes the focused compatibility comparison with limitations. Release and production migration remain BLOCKED.** This supersedes the Alpine recommendation. The one recommended deployment target, conditional on security clearance, is Docker Hardened PostgreSQL 17 Debian 13 on Linux AMD64.

```text
dhi.io/postgres@sha256:c1795a73bf35f6a39c4aee3a6f2f5f3016c52869b22601c7ecf292f263db7dab
```

Debian matched all 41 synthetic sort positions, bidirectional keyset pages, text comparisons and financial aggregates. Alpine differed even with the requested locale name. ICU exposure is mitigated for the fixed UTF8 workflow but no backport was verified. Require a patch or reviewed risk acceptance plus libxml2 and ACL dispositions. The libc version changes from 2.36 to 2.41. Require separately approved Debian restore and index validation before cutover. See the [Docker checkpoint](DOCKER_SECURITY_CHECKPOINT.md#final-icu-and-collation-decision--27-december-2026).
