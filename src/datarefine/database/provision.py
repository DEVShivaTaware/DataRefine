"""Bootstrap application roles with constrained PostgreSQL privileges."""

from psycopg2 import sql

from datarefine.config import DatabaseSettings
from datarefine.database.connection import DatabaseError, transaction


def provision_roles(settings: DatabaseSettings) -> None:
    """Create missing roles without changing existing passwords or unrelated roles."""

    roles = (
        (settings.migration_user, settings.migration_password),
        (settings.writer_user, settings.writer_password),
        (settings.analyst_user, settings.analyst_password),
    )
    with transaction(settings, "bootstrap") as connection:  # noqa: SIM117
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT datname FROM pg_database WHERE datallowconn "
                "AND datname NOT IN (%s, 'postgres', 'template1')",
                (settings.database,),
            )
            if cursor.fetchone() is not None:
                raise DatabaseError("Instance contains an unrelated connectable database")
            for name, password in roles:
                cursor.execute(
                    "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolinherit "
                    "FROM pg_roles WHERE rolname = %s", (name,),
                )
                existing = cursor.fetchone()
                if existing is None:
                    cursor.execute(
                        sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB "
                                "NOCREATEROLE NOINHERIT PASSWORD %s").format(sql.Identifier(name)),
                        (password,),
                    )
                elif existing != (True, False, False, False, False):
                    raise DatabaseError("Existing application role has unexpected attributes")
            database = sql.Identifier(settings.database)
            cursor.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(database))
            for system_database in ("postgres", "template1"):
                cursor.execute(
                    sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(
                        sql.Identifier(system_database),
                    )
                )
            cursor.execute(sql.SQL("REVOKE ALL ON SCHEMA public FROM PUBLIC"))
            for name, _ in roles:
                cursor.execute(
                    sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                        database, sql.Identifier(name),
                    )
                )


def grant_initial_schema_create(settings: DatabaseSettings) -> None:
    """Temporarily allow the migration owner to create its initial schema."""

    with transaction(settings, "bootstrap") as connection:  # noqa: SIM117
        with connection.cursor() as cursor:
            cursor.execute(
                sql.SQL("GRANT CREATE ON DATABASE {} TO {}").format(
                    sql.Identifier(settings.database), sql.Identifier(settings.migration_user),
                )
            )


def revoke_schema_create(settings: DatabaseSettings) -> None:
    """Remove database-wide CREATE after migrations, including on failure."""

    with transaction(settings, "bootstrap") as connection:  # noqa: SIM117
        with connection.cursor() as cursor:
            cursor.execute(
                sql.SQL("REVOKE CREATE ON DATABASE {} FROM {}").format(
                    sql.Identifier(settings.database), sql.Identifier(settings.migration_user),
                )
            )
