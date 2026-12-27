# Phase 21 threat model

DataRefine runs on one trusted Windows desktop. A user can receive malformed files, select the wrong destination, lose connectivity or interrupt work. An unrelated local process can change an input or leave stale output. Protect original bytes, the identity of each publication, financial precision, private values, access keys, database boundaries and the host's capacity.

| Boundary and input | Failure or abuse | Control and residual exposure |
| --- | --- | --- |
| File picker, drag/drop and inbox | Traversal, aliasing, replacement, incomplete writes | Local paths, link checks, stable capture, digest and final identity comparisons. An actor able to replace parent directories between checks remains outside the guarantee. |
| CSV and workbook readers | Malformed records, decompression, formulas and external relationships | Size, cell, expansion, member and content limits. Read XLSX as binary. Reject unsupported relationships, formulas and errors. Record and cell limits do not constitute a process memory quota. |
| Generic profile and cleaning proposal | Wrong type, silent row changes or unintended disclosure | Preview and review before commit. Sensitive columns omitted from projected rows. Header and sampled-value detection can miss private content. Original snapshots still contain private data. |
| Retail processing | Customer linkage or inaccurate totals | HMAC pseudonyms, restricted outputs, decimal reconciliation and independent audit. Key custody and ground truth remain external responsibilities. |
| PostgreSQL | SQL injection, privilege escalation, stale generation | Fixed templates, bound values, generated identifiers, read-only analyst or isolated reader, statement limits and generation checks. Administrative credentials remain local. |
| Docker and subprocesses | Unintended commands, resource deletion or credential disclosure | Structured arguments, explicit service labels and project names, localhost binding and restricted cleanup. Trusted executable search paths and Docker daemon access are prerequisites. Docker administrators can inspect the environment. |
| Reports and Qt WebEngine | Active markup, data leakage or remote loading | Approved local resources, same-page navigation, restrictive CSP, JSON payloads, rich-text canvas tooltips and plain QML text. Avoid adding a privileged WebChannel or executing report content. Native decoder security still depends on patched dependencies. |
| Settings and diagnostics | Tampering with limits, accidental upload or leaked paths | Typed bounded schema, no stored credentials or watch consent, sanitized JSON allowlist, local-only export. Protect the checkout and per-user storage. |
| Export and overwrite | Formulas, links and unintended file loss | Approved columns, formula guards on text, native confirmation or create-only writes, checked temporary publication. Review exports before sharing. |
| Workers, watchers and publication | Stale responses, concurrent edits, mixed database and report identities | Version tokens, serialized generic jobs, locks, staged publication and journal recovery. Power loss and simultaneous hostile modification are not proven safe. |
| Retention and removal | Wrong dataset, unrelated files or interrupted deletion | Validate journal entries, generation contents and container ownership. Only confirmed archived entries or eligible retired versions may be removed by users. Preserve evidence on unexpected inventory. |

The local operator, operating system, interpreter, installed dependencies and Docker runtime must be trustworthy. A fully compromised workstation, an attacker able to rewrite all manifests, and a malicious database administrator are outside this model. Review the [audit](SECURITY_AUDIT_FINAL.md) before redistribution.
