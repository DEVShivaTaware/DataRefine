"""Read-only verification of the DataRefine schema and role boundaries."""

from psycopg2 import sql

from datarefine.config import DatabaseSettings
from datarefine.database.connection import DatabaseError, check_connection, transaction

TABLES = (
    "customers", "products", "invoices", "pipeline_runs",
    "transaction_items",
)
INDEXES = (
    "transaction_items_invoice_idx", "transaction_items_stock_idx",
    "transaction_items_date_idx", "transaction_items_run_idx",
    "transaction_items_type_idx", "invoices_customer_idx",
    "invoices_country_idx",
)


def verify_database(settings: DatabaseSettings) -> dict:
    """Check schema ownership, constraints, indexes, grants, and row counts."""

    for role in ("bootstrap", "migration", "writer", "analyst"):
        check_connection(settings, role)
    with transaction(settings, "bootstrap") as connection:  # noqa: SIM117
        with connection.cursor() as cursor:
            cursor.execute("SHOW server_version")
            version = cursor.fetchone()[0]
            cursor.execute(
                "SELECT pg_get_userbyid(nspowner) FROM pg_namespace "
                "WHERE nspname = 'datarefine'"
            )
            owner = cursor.fetchone()
            if owner is None or owner[0] != settings.migration_user:
                raise DatabaseError("Application schema owner is invalid")
            cursor.execute(
                "SELECT relname, pg_get_userbyid(relowner) FROM pg_class "
                "WHERE relnamespace = 'datarefine'::regnamespace AND relkind = 'r'"
            )
            owners = dict(cursor.fetchall())
            if set(owners) != set(TABLES) | {"schema_migrations"} or any(
                value != settings.migration_user for value in owners.values()
            ):
                raise DatabaseError("Application tables or owners are invalid")
            cursor.execute(
                "SELECT conname FROM pg_constraint "
                "WHERE connamespace = 'datarefine'::regnamespace"
            )
            constraints = {row[0] for row in cursor.fetchall()}
            expected_constraints = {
                "transaction_items_exact_amount", "transaction_items_run_source_unique",
                "transaction_items_pkey", "transaction_items_invoice_number_fkey",
                "transaction_items_stock_code_fkey",
                "transaction_items_pipeline_run_id_fkey",
                "invoices_customer_key_fkey", "pipeline_runs_completed_fields",
            }
            if not expected_constraints <= constraints:
                raise DatabaseError("Expected database constraints are missing")
            cursor.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = 'datarefine'"
            )
            indexes = {row[0] for row in cursor.fetchall()}
            if not set(INDEXES) <= indexes:
                raise DatabaseError("Expected analytical indexes are missing")
            cursor.execute(
                "SELECT version FROM datarefine.schema_migrations ORDER BY version"
            )
            migrations = [row[0] for row in cursor.fetchall()]
            if len(migrations) != 5:
                raise DatabaseError("Migration history is incomplete")
            cursor.execute(
                "SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolinherit "
                "FROM pg_roles WHERE rolname IN (%s, %s, %s)",
                (settings.migration_user, settings.writer_user, settings.analyst_user),
            )
            roles = {row[0]: row[1:] for row in cursor.fetchall()}
            if len(roles) != 3 or any(values != (False, False, False, False) for values in roles.values()):
                raise DatabaseError("Application role attributes are too broad")
            cursor.execute(
                "SELECT COUNT(*) FROM pg_auth_members WHERE member IN "
                "(SELECT oid FROM pg_roles WHERE rolname IN (%s, %s, %s))",
                (settings.migration_user, settings.writer_user, settings.analyst_user),
            )
            if cursor.fetchone()[0]:
                raise DatabaseError("Application roles have unintended memberships")
            for name in (settings.migration_user, settings.writer_user, settings.analyst_user):
                cursor.execute(
                    "SELECT has_database_privilege(%s, %s, 'CONNECT'), "
                    "has_database_privilege(%s, %s, 'CREATE'), "
                    "has_database_privilege(%s, 'postgres', 'CONNECT'), "
                    "has_database_privilege(%s, 'template1', 'CONNECT')",
                    (name, settings.database, name, settings.database, name, name),
                )
                connect, create, other_postgres, other_template = cursor.fetchone()
                if not connect or create or other_postgres or other_template:
                    raise DatabaseError("Application database privileges are too broad")
            for name, expected in ((settings.writer_user, True), (settings.analyst_user, False)):
                cursor.execute(
                    "SELECT has_database_privilege(%s, %s, 'TEMPORARY')",
                    (name, settings.database),
                )
                if cursor.fetchone()[0] != expected:
                    raise DatabaseError("Temporary staging privilege is invalid")
            application_rows = 0
            for table in TABLES:
                qualified = f"datarefine.{table}"
                for role, expect_write in (
                    (settings.writer_user, True), (settings.analyst_user, False),
                ):
                    cursor.execute(
                        "SELECT has_table_privilege(%s, %s, 'SELECT'), "
                        "has_table_privilege(%s, %s, 'INSERT'), "
                        "has_table_privilege(%s, %s, 'UPDATE'), "
                        "has_table_privilege(%s, %s, 'DELETE'), "
                        "has_table_privilege(%s, %s, 'TRUNCATE')",
                        (role, qualified, role, qualified, role, qualified,
                         role, qualified, role, qualified),
                    )
                    select, insert, update, delete, truncate = cursor.fetchone()
                    if not select or insert != expect_write or update != expect_write or delete or truncate:
                        raise DatabaseError("Application table privileges are invalid")
                cursor.execute(
                    sql.SQL("SELECT COUNT(*) FROM {}.{}").format(
                        sql.Identifier("datarefine"), sql.Identifier(table),
                    )
                )
                application_rows += cursor.fetchone()[0]
            for role in (settings.writer_user, settings.analyst_user):
                cursor.execute(
                    "SELECT has_table_privilege(%s, 'datarefine.schema_migrations', 'SELECT')",
                    (role,),
                )
                if cursor.fetchone()[0]:
                    raise DatabaseError("Migration history is exposed to an application role")
            cursor.execute(
                "SELECT has_schema_privilege(%s, 'datarefine', 'CREATE'), "
                "has_schema_privilege(%s, 'datarefine', 'USAGE')",
                (settings.writer_user, settings.writer_user),
            )
            if cursor.fetchone() != (False, True):
                raise DatabaseError("Writer schema privileges are invalid")
            cursor.execute(
                "SELECT has_schema_privilege(%s, 'datarefine', 'CREATE'), "
                "has_schema_privilege(%s, 'datarefine', 'USAGE')",
                (settings.analyst_user, settings.analyst_user),
            )
            if cursor.fetchone() != (False, True):
                raise DatabaseError("Analyst schema privileges are invalid")
    return {
        "postgresql_version": version,
        "schema": "datarefine", "tables": list(TABLES),
        "constraint_count": len(constraints), "index_count": len(indexes),
        "migrations": migrations, "application_rows": application_rows,
        "role_permissions_verified": True,
    }
