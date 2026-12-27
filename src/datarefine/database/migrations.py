"""Versioned, checksum-verified, transactional PostgreSQL migrations."""

import hashlib
import re
from pathlib import Path

from psycopg2 import sql

from datarefine.config import DatabaseSettings
from datarefine.database.connection import DatabaseError, transaction

MIGRATION_NAME = re.compile(r"\d{3}_[a-z0-9_]+\.sql\Z")
EXPECTED_VERSIONS = (
    "001_create_schema.sql", "002_create_tables.sql",
    "003_create_indexes.sql", "004_configure_permissions.sql",
    "005_grant_temp_staging.sql",
)


def _migration_files(root: Path) -> list[Path]:
    directory = root / "sql" / "migrations"
    if (directory.is_symlink()
            or (hasattr(directory, "is_junction") and directory.is_junction())
            or not directory.resolve().is_relative_to(root.resolve())):
        raise DatabaseError("Migration directory is outside the approved project")
    files = sorted(directory.glob("*.sql"))
    if tuple(path.name for path in files) != EXPECTED_VERSIONS:
        raise DatabaseError("Migration set is missing or unexpected")
    if any(not MIGRATION_NAME.fullmatch(path.name) or path.is_symlink()
           or path.resolve().parent != directory.resolve() for path in files):
        raise DatabaseError("Migration filename or path is invalid")
    return files


def _render_migration(source: str, settings: DatabaseSettings, connection) -> str:
    """Compose only trusted role identifiers into the permissions migration."""

    replacements = {
        "{{WRITER_ROLE}}": sql.Identifier(settings.writer_user).as_string(connection),
        "{{ANALYST_ROLE}}": sql.Identifier(settings.analyst_user).as_string(connection),
        "{{DATABASE_NAME}}": sql.Identifier(settings.database).as_string(connection),
    }
    for marker, identifier in replacements.items():
        source = source.replace(marker, identifier)
    if "{{" in source or "}}" in source:
        raise DatabaseError("Migration contains an unresolved identifier")
    return source


def apply_migrations(settings: DatabaseSettings, root: Path) -> tuple[list[str], list[str]]:
    """Apply pending files in order and reject edits to recorded migrations."""

    applied: list[str] = []
    skipped: list[str] = []
    for path in _migration_files(root):
        source_bytes = path.read_bytes()
        checksum = hashlib.sha256(source_bytes).hexdigest()
        source = source_bytes.decode("utf-8")
        role = "bootstrap" if path.name == "005_grant_temp_staging.sql" else "migration"
        with transaction(settings, role) as connection:  # noqa: SIM117
            with connection.cursor() as cursor:
                cursor.execute("SELECT to_regclass('datarefine.schema_migrations')")
                history_exists = cursor.fetchone()[0] is not None
                recorded = None
                if history_exists:
                    cursor.execute(
                        "SELECT checksum_sha256 FROM datarefine.schema_migrations WHERE version = %s",
                        (path.name,),
                    )
                    row = cursor.fetchone()
                    recorded = row[0] if row else None
                if recorded is not None:
                    if recorded != checksum:
                        raise DatabaseError("Previously applied migration was modified")
                    skipped.append(path.name)
                    continue
                cursor.execute(_render_migration(source, settings, connection))
                cursor.execute(
                    "INSERT INTO datarefine.schema_migrations (version, checksum_sha256) "
                    "VALUES (%s, %s)", (path.name, checksum),
                )
                applied.append(path.name)
    return applied, skipped
