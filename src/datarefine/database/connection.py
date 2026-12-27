"""Credential-safe PostgreSQL connection helpers for distinct application roles."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

import psycopg2
from psycopg2.extensions import connection as PGConnection
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.exc import SQLAlchemyError

from datarefine.config import DatabaseSettings

Role = Literal["bootstrap", "migration", "writer", "analyst"]


class DatabaseError(RuntimeError):
    """A sanitized database failure."""


def _credentials(settings: DatabaseSettings, role: Role) -> tuple[str, str]:
    return {
        "bootstrap": (settings.bootstrap_user, settings.bootstrap_password),
        "migration": (settings.migration_user, settings.migration_password),
        "writer": (settings.writer_user, settings.writer_password),
        "analyst": (settings.analyst_user, settings.analyst_password),
    }[role]


def connect(settings: DatabaseSettings, role: Role) -> PGConnection:
    """Open one bounded psycopg2 connection without exposing its DSN."""

    user, password = _credentials(settings, role)
    try:
        return psycopg2.connect(
            dbname=settings.database, user=user, password=password,
            host=settings.host, port=settings.port, connect_timeout=5,
            options="-c statement_timeout=30000 -c application_name=datarefine_setup",
        )
    except psycopg2.Error:
        raise DatabaseError("Database connection failed") from None


@contextmanager
def transaction(settings: DatabaseSettings, role: Role) -> Iterator[PGConnection]:
    """Commit on success, rollback on failure, and always close the connection."""

    connection = connect(settings, role)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def sqlalchemy_engine(settings: DatabaseSettings, role: Role) -> Engine:
    """Create a bounded SQLAlchemy engine without printing a credential URL."""

    user, password = _credentials(settings, role)
    url = URL.create(
        "postgresql+psycopg2", username=user, password=password,
        host=settings.host, port=settings.port, database=settings.database,
    )
    return create_engine(
        url, pool_pre_ping=True, hide_parameters=True,
        connect_args={"connect_timeout": 5, "options": "-c statement_timeout=30000"},
    )


def check_connection(settings: DatabaseSettings, role: Role) -> None:
    """Run a parameter-free health query through SQLAlchemy and dispose the pool."""

    engine = sqlalchemy_engine(settings, role)
    try:
        with engine.connect() as connection:
            if connection.execute(text("SELECT 1")).scalar_one() != 1:
                raise DatabaseError("Database health check failed")
    except SQLAlchemyError:
        raise DatabaseError("Database health check failed") from None
    finally:
        engine.dispose()
