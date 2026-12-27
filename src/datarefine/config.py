"""Project paths and environment-backed settings."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from datarefine.runtime import workspace

PROJECT_ROOT = workspace()
DEFAULT_MAX_INPUT_FILE_SIZE_MB = 100
ROLE_NAME = re.compile(r"[a-z_][a-z0-9_]*\Z")


@dataclass(frozen=True)
class Settings:
    """Validated paths and settings used by the pipeline."""

    project_root: Path
    raw_dir: Path
    processed_dir: Path
    rejected_dir: Path
    reports_dir: Path
    logs_dir: Path
    max_input_file_size_bytes: int
    database_url: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class DatabaseSettings:
    """Local PostgreSQL settings; passwords are hidden from repr output."""

    database: str
    bootstrap_user: str
    bootstrap_password: str = field(repr=False)
    host: str = "127.0.0.1"
    port: int = 5432
    migration_user: str = ""
    migration_password: str = field(default="", repr=False)
    writer_user: str = ""
    writer_password: str = field(default="", repr=False)
    analyst_user: str = ""
    analyst_password: str = field(default="", repr=False)


def load_database_settings() -> DatabaseSettings:
    """Validate local-only database names and required environment credentials."""

    load_dotenv(PROJECT_ROOT / ".env", override=False)
    names = {key: os.getenv(key, "") for key in (
        "POSTGRES_DB", "POSTGRES_USER", "DB_MIGRATION_USER",
        "DB_WRITER_USER", "DB_ANALYST_USER",
    )}
    if names["POSTGRES_DB"] != "datarefine":
        raise ValueError("POSTGRES_DB must be datarefine")
    if any(not ROLE_NAME.fullmatch(value) for key, value in names.items() if key != "POSTGRES_DB"):
        raise ValueError("Database role names must use lowercase letters, digits, or underscores")
    users = [names[key] for key in ("POSTGRES_USER", "DB_MIGRATION_USER", "DB_WRITER_USER", "DB_ANALYST_USER")]
    if len(set(users)) != len(users):
        raise ValueError("Database role names must be distinct")
    passwords = {key: os.getenv(key, "") for key in (
        "POSTGRES_PASSWORD", "DB_MIGRATION_PASSWORD", "DB_WRITER_PASSWORD",
        "DB_ANALYST_PASSWORD",
    )}
    if any(len(value) < 32 or "<" in value or ">" in value for value in passwords.values()):
        raise ValueError("Database passwords are missing or invalid")
    host = os.getenv("POSTGRES_HOST", "127.0.0.1")
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("POSTGRES_HOST must be loopback")
    try:
        port = int(os.getenv("POSTGRES_PORT", "5432"))
    except ValueError as exc:
        raise ValueError("POSTGRES_PORT must be a valid port") from exc
    if not 1 <= port <= 65535:
        raise ValueError("POSTGRES_PORT must be a valid port")
    return DatabaseSettings(
        names["POSTGRES_DB"], names["POSTGRES_USER"],
        passwords["POSTGRES_PASSWORD"], host, port,
        names["DB_MIGRATION_USER"], passwords["DB_MIGRATION_PASSWORD"],
        names["DB_WRITER_USER"], passwords["DB_WRITER_PASSWORD"],
        names["DB_ANALYST_USER"], passwords["DB_ANALYST_PASSWORD"],
    )


def load_settings() -> Settings:
    """Read local settings without displaying sensitive environment values."""

    load_dotenv(PROJECT_ROOT / ".env", override=False)
    raw_limit = os.getenv(
        "DATAREFINE_MAX_INPUT_FILE_SIZE_MB",
        str(DEFAULT_MAX_INPUT_FILE_SIZE_MB),
    )
    try:
        max_size_mb = int(raw_limit)
    except ValueError as exc:
        raise ValueError(
            "DATAREFINE_MAX_INPUT_FILE_SIZE_MB must be a positive integer"
        ) from exc
    if max_size_mb <= 0:
        raise ValueError(
            "DATAREFINE_MAX_INPUT_FILE_SIZE_MB must be a positive integer"
        )

    return Settings(
        project_root=PROJECT_ROOT,
        raw_dir=PROJECT_ROOT / "data" / "raw",
        processed_dir=PROJECT_ROOT / "data" / "processed",
        rejected_dir=PROJECT_ROOT / "data" / "rejected",
        reports_dir=PROJECT_ROOT / "reports",
        logs_dir=PROJECT_ROOT / "logs",
        max_input_file_size_bytes=max_size_mb * 1024 * 1024,
        database_url=os.getenv("DATAREFINE_DATABASE_URL"),
    )
