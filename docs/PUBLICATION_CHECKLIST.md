# Phase 23 private repository checkpoint

**Recommendation** — Start with a private repository named `datarefine` and a proposed `main` branch. Keep releases disabled pending review. No publication action is authorized.

## Suggested GitHub description

Windows desktop and Python CLI for profiling, cleaning and reconciling retail transactions with PostgreSQL, interactive Qt dashboards and reproducible SQL reports.

## Suggested topics

`python` `postgresql` `etl` `data-cleaning` `data-quality` `data-profiling` `exploratory-data-analysis` `sql` `pandas` `pyside6` `qml` `echarts` `docker-compose` `pytest` `pyinstaller`

## Local preparation

- [x] [README](../README.md) includes architecture, native screenshots, setup and build instructions. The screenshots show retail aggregates from Phase 21.
- [x] [MIT](../LICENSE) matches [SPDX](https://spdx.org/licenses/MIT.html) with the approved 2026 copyright. [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) by Daqing Chen (2012) retains CC BY 4.0 attribution. Preserve the ECharts license and notice and Windows notice.
- [x] Review the [initial inventory](INITIAL_COMMIT_INVENTORY.md), notebook outputs and aggregate exports. Retain the historical Phase 9 readiness JSON as dated evidence only.
- [x] Review [.github workflow](../.github/workflows/ci.yml) with read-only contents, SHA-pinned actions, synthetic PostgreSQL integration and OSV audit including GUI and build dependencies. YAML, shell and embedded Python syntax checked locally. Linux quality jobs omit optional Qt dependencies. The audit skips the editable project itself.
- [x] Configure [monthly Dependabot updates](../.github/dependabot.yml) for pip, GitHub Actions and [Docker Compose](https://docs.github.com/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories).

## Approval gates

- [ ] Obtain approval before staging even the reviewed files. Compare the proposed index against this inventory and inspect any changes, especially new reports, screenshots and notebook outputs. Ignore rules only protect untracked files.
- [ ] Obtain explicit permission for commit, private remote creation and push. Check hosted jobs and dependency alerts after authorized upload. Require review before merging changes.
- [ ] Before broader access, resolve the [image findings](DOCKER_SECURITY_CHECKPOINT.md), including ICU, libxml2 and ACL. Address the [stability and synchronization gaps](../README.md#limitations-licensing-and-author) and confirm third-party redistribution obligations. Public source access and binary distribution each require separate approval.
