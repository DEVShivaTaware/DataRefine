"""Set up the isolated PostgreSQL service, roles, and application schema."""

import logging
import sys

from datarefine.config import load_database_settings, load_settings
from datarefine.database.configuration import ensure_local_database_environment
from datarefine.database.connection import DatabaseError
from datarefine.database.docker import (
    DockerError,
    find_docker,
    start_postgres,
    verify_binding,
    verify_docker,
    verify_port,
    wait_for_health,
)
from datarefine.database.migrations import apply_migrations
from datarefine.database.provision import (
    grant_initial_schema_create,
    provision_roles,
    revoke_schema_create,
)
from datarefine.database.verify import verify_database

LOGGER = logging.getLogger(__name__)


def main() -> int:
    """Apply idempotent setup with sanitized failures and explicit exit codes."""

    settings = load_settings()
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=settings.logs_dir / "database_setup.log", encoding="utf-8",
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        force=True,
    )
    try:
        docker = find_docker()
        docker_version, compose_version = verify_docker(docker, settings.project_root)
    except DockerError as exc:
        LOGGER.error("Docker unavailable: type=%s", type(exc).__name__)
        print(f"Docker is not operational: {exc}", file=sys.stderr)
        return 2
    try:
        added = ensure_local_database_environment(settings.project_root)
        database = load_database_settings()
    except (ValueError, OSError) as exc:
        LOGGER.error("Database configuration failed: type=%s", type(exc).__name__)
        print("Database configuration is missing or invalid", file=sys.stderr)
        return 3
    try:
        verify_port(docker, settings.project_root, database.port)
        start_postgres(docker, settings.project_root)
        wait_for_health(docker, settings.project_root)
        verify_binding(docker, settings.project_root, database.port)
    except DockerError as exc:
        LOGGER.error("PostgreSQL container startup failed: type=%s", type(exc).__name__)
        print(f"PostgreSQL container setup failed: {exc}", file=sys.stderr)
        return 4
    try:
        provision_roles(database)
        grant_initial_schema_create(database)
        try:
            applied, skipped = apply_migrations(database, settings.project_root)
        finally:
            revoke_schema_create(database)
        verification = verify_database(database)
    except (DatabaseError, OSError, ValueError) as exc:
        LOGGER.error("Database schema setup failed: type=%s", type(exc).__name__)
        print("Database schema setup failed; inspect local log for failure type", file=sys.stderr)
        return 5
    except Exception as exc:  # noqa: BLE001 - avoid credential-bearing driver errors
        LOGGER.error("Database schema setup failed: type=%s", type(exc).__name__)
        print("Unexpected database setup failure", file=sys.stderr)
        return 6
    LOGGER.info(
        "Database setup complete: applied=%d skipped=%d tables=%d",
        len(applied), len(skipped), len(verification["tables"]),
    )
    print(
        f"Database ready: {verification['postgresql_version']}; "
        f"tables={len(verification['tables'])}; applied={len(applied)}; "
        f"already_applied={len(skipped)}; empty={verification['application_rows'] == 0}"
    )
    print(f"Docker: {docker_version}; {compose_version}; new local settings={len(added)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
