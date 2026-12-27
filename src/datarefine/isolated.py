"""Provision fresh, separately credentialed pipeline workspaces."""

import secrets
import shutil
from pathlib import Path

from datarefine.config import PROJECT_ROOT as ROOT


def copy_project(
    destination: Path, project: str, port: int, key: str | None = None
) -> None:
    """Copy code and the verified workbook, leaving all outputs absent."""

    for name in ("src", "scripts", "sql", "docs"):
        shutil.copytree(
            ROOT / name,
            destination / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for name in (
        "compose.yaml",
        "pyproject.toml",
        "requirements.txt",
        "requirements-dev.txt",
        "README.md",
    ):
        shutil.copy2(ROOT / name, destination / name)
    for name in (
        "data/raw",
        "data/processed",
        "data/rejected",
        "reports/quality",
        "reports/analysis",
        "reports/charts",
        "logs",
    ):
        (destination / name).mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        ROOT / "data/raw/online_retail_II.xlsx",
        destination / "data/raw/online_retail_II.xlsx",
    )
    credentials = {
        "DATAREFINE_ISOLATED_RUN": "1",
        "DATAREFINE_COMPOSE_PROJECT": project,
        "DATAREFINE_POSTGRES_CONTAINER": f"{project}-postgres",
        "DATAREFINE_MAX_INPUT_FILE_SIZE_MB": "100",
        "CUSTOMER_HMAC_KEY": key or secrets.token_hex(32),
        "POSTGRES_DB": "datarefine",
        "POSTGRES_USER": "datarefine_bootstrap",
        "POSTGRES_PASSWORD": secrets.token_urlsafe(36),
        "POSTGRES_HOST": "127.0.0.1",
        "POSTGRES_PORT": str(port),
        "DB_MIGRATION_USER": "datarefine_migration",
        "DB_MIGRATION_PASSWORD": secrets.token_urlsafe(36),
        "DB_WRITER_USER": "datarefine_writer",
        "DB_WRITER_PASSWORD": secrets.token_urlsafe(36),
        "DB_ANALYST_USER": "datarefine_analyst",
        "DB_ANALYST_PASSWORD": secrets.token_urlsafe(36),
    }
    (destination / ".env").write_text(
        "".join(f"{key}={value}\n" for key, value in credentials.items()),
        encoding="utf-8",
    )
