# Contributing to DataRefine

Create a branch such as `docs/readme-clarity`, `fix/audit-validation`, or `test/loader-rollback`. Keep changes focused and explain the data or security impact in the pull request.

Set up Python 3.14, an isolated `.venv`, and the pinned dependencies as described in [README.md](README.md). Use type hints, docstrings, PEP 8, modular boundaries, and parameterized SQL. Run the complete applicable pytest suite, Ruff, Python compilation, and `pip check`; run `pip-audit` when dependencies change. Database changes require a new migration and isolated integration tests. Update documentation and measured reports when behavior or definitions change.

Do not commit `.env`, credentials, HMAC keys, raw/processed/rejected datasets, database volumes, logs, customer identifiers, or customer pseudonyms. Use synthetic fixtures for tests and screenshots. Preserve the original workbook and never silently remove or alter records. Review public notebook outputs and charts for private data. Report suspected vulnerabilities privately according to [SECURITY.md](SECURITY.md).

Pull requests should state the purpose, affected components, tests actually run, any skipped checks, schema or metric changes, and remaining limitations. Do not claim a remote CI result before the workflow runs. Repository-owner approval is required before publication or release.
