"""Preserve local configuration while creating missing database credentials."""

import os
import secrets
import tempfile
from pathlib import Path

from datarefine.config import PROJECT_ROOT

DEFAULTS = {
    "POSTGRES_DB": "datarefine",
    "POSTGRES_USER": "datarefine_bootstrap",
    "POSTGRES_HOST": "127.0.0.1",
    "POSTGRES_PORT": "5432",
    "DB_MIGRATION_USER": "datarefine_migration",
    "DB_WRITER_USER": "datarefine_writer",
    "DB_ANALYST_USER": "datarefine_analyst",
}
PASSWORD_KEYS = (
    "POSTGRES_PASSWORD", "DB_MIGRATION_PASSWORD", "DB_WRITER_PASSWORD",
    "DB_ANALYST_PASSWORD",
)


def ensure_local_database_environment(root: Path = PROJECT_ROOT) -> tuple[str, ...]:
    """Append only absent local settings, never replacing existing values."""

    path = root / ".env"
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    keys = {
        line.partition("=")[0].strip()
        for line in existing.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    additions = {
        key: value for key, value in DEFAULTS.items()
        if key not in keys and key not in os.environ
    }
    for key in PASSWORD_KEYS:
        if key not in keys and key not in os.environ:
            additions[key] = secrets.token_urlsafe(36)
    if not additions:
        return ()
    content = existing
    if content and not content.endswith("\n"):
        content += "\n"
    content += "".join(f"{key}={value}\n" for key, value in additions.items())
    if not path.exists():
        with path.open("x", encoding="utf-8") as handle:
            handle.write(content)
    else:
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=root, prefix=".env-",
                delete=False,
            ) as handle:
                temporary = Path(handle.name)
                handle.write(content)
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return tuple(additions)
