"""Root-scoped routing for immutable retail workspaces."""

import re
from dataclasses import replace
from pathlib import Path

from dotenv import dotenv_values

from datarefine.config import PROJECT_ROOT, DatabaseSettings


def analyst_for(root: Path, default: DatabaseSettings) -> DatabaseSettings:
    """Keep existing callers on their configured analyst unless reading an owned generation."""
    if (
        not re.fullmatch("[a-f0-9]{32}", root.name)
        or root.parent.parent != PROJECT_ROOT / "logs"
    ):
        return default
    file = root / ".env"
    if file.resolve() != file or not file.is_file() or file.stat().st_size > 4096:
        raise ValueError
    values = dotenv_values(file, interpolate=False)
    project = "datarefine-isolated-" + root.name[:8]
    port = int(values["POSTGRES_PORT"])
    if not (
        values["DATAREFINE_ISOLATED_RUN"] == "1"
        and values["DATAREFINE_COMPOSE_PROJECT"] == project
        and values["DATAREFINE_POSTGRES_CONTAINER"] == project + "-postgres"
        and values["POSTGRES_HOST"] == "127.0.0.1"
        and values["DB_ANALYST_USER"] == "datarefine_analyst"
        and 1024 < port < 65536
        and port != default.port
    ):
        raise ValueError
    return replace(
        default,
        host="127.0.0.1",
        port=port,
        analyst_user=values["DB_ANALYST_USER"],
        analyst_password=values["DB_ANALYST_PASSWORD"],
        migration_password="",
        writer_password="",
        bootstrap_password="",
    )
