"""Per-dataset PostgreSQL service with generated roles and generation schemas."""

import json
import re
import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import psycopg2
from psycopg2 import sql
from psycopg2.extras import execute_values

from datarefine.database.docker import _run, find_docker
from datarefine.pipeline_publication import checked

from . import check
from .engine import public


def run(home: Path, *args: str) -> str:
    return _run(find_docker(), list(args), home)


def token(s: str) -> str:
    check(re.fullmatch("[0-9a-f]{32}", s))
    return s


def container(home: Path) -> str:
    return "datarefine-table-" + token(home.name)


def start(home: Path) -> None:
    """Never pass a password on the command line or use a retail endpoint."""
    name = container(home)
    file = checked(home, "private.json")
    initialized = checked(home, "roles.ready")
    if initialized.exists():
        check(file.is_file() and owned(home), "Isolated database unavailable")
        if run(home, "inspect", "--format", "{{.State.Running}}", name) != "true":
            run(home, "start", name)
            for _ in range(60):
                try:
                    with session(home, "reader"):
                        return
                except psycopg2.OperationalError:
                    time.sleep(0.5)
            check(False, "Isolated database unavailable")
        return
    if not file.exists():
        with file.open("x", encoding="ascii") as f:
            json.dump(
                {k: secrets.token_hex(32) for k in ("postgres", "loader", "reader")}, f
            )
    if not run(home, "ps", "-aq", "--filter", "name=^/" + name + "$"):
        env = checked(home, "bootstrap.env")
        with env.open("w", encoding="ascii") as f:
            f.write("POSTGRES_PASSWORD=" + secrets_for(home)["postgres"] + "\n")
        try:
            run(
                home,
                "run",
                "-d",
                "--pull=never",
                "--name",
                name,
                "--label",
                "datarefine.table=" + home.name,
                "--env-file",
                env.name,
                "-p",
                "127.0.0.1::5432",
                "postgres:17.12-bookworm",
            )
        finally:
            env.unlink(missing_ok=True)
    check(owned(home))
    if run(home, "inspect", "--format", "{{.State.Running}}", name) != "true":
        run(home, "start", name)
    for _ in range(60):
        try:
            with session(home, "postgres") as cur:
                cur.execute("REVOKE ALL ON DATABASE postgres FROM PUBLIC")
                cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
                for role in ("loader", "reader"):
                    cur.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,))
                    if not cur.fetchone():
                        cur.execute(
                            sql.SQL("CREATE ROLE {} LOGIN PASSWORD %s").format(
                                sql.Identifier(role)
                            ),
                            (secrets_for(home)[role],),
                        )
                cur.execute("GRANT CONNECT ON DATABASE postgres TO loader,reader")
            initialized.touch(exist_ok=False)
            return
        except psycopg2.OperationalError:
            time.sleep(0.5)
    check(False, "Isolated PostgreSQL did not become ready")


def owned(home: Path) -> bool:
    return (
        run(
            home,
            "inspect",
            "--format",
            '{{index .Config.Labels "datarefine.table"}}',
            container(home),
        )
        == home.name
    )


def remove(home: Path) -> None:
    """Retire the exact tagged container and its anonymous data volume."""
    name = container(home)
    if run(home, "ps", "-aq", "--filter", "name=^/" + name + "$"):
        check(owned(home))
        run(home, "rm", "-fv", name)


def secrets_for(home: Path) -> dict:
    path = checked(home, "private.json")
    check(path.stat().st_size < 1024)
    return json.loads(path.read_bytes())


@contextmanager
def session(home: Path, role: str) -> Iterator:
    name = container(home)
    check(owned(home))
    endpoint = run(home, "port", name, "5432/tcp")
    check(re.fullmatch(r"127\.0\.0\.1:\d+", endpoint))
    conn = psycopg2.connect(
        host="127.0.0.1",
        port=int(endpoint.split(":")[1]),
        dbname="postgres",
        user=role,
        password=secrets_for(home)[role],
        connect_timeout=3,
        options="-c statement_timeout=30000",
    )
    try:
        conn.set_session(readonly=role == "reader")
        with conn, conn.cursor() as cur:
            yield cur
    finally:
        conn.close()


def schema(gen: str) -> sql.Identifier:
    return sql.Identifier("g" + token(gen))


def drop(home: Path, gen: str) -> None:
    with session(home, "postgres") as cur:
        cur.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(schema(gen)))


def dtype(c: dict) -> str:
    return {
        "Integer": "numeric",
        "Float": "numeric",
        "Decimal": "numeric",
        "Boolean": "boolean",
        "Date": "date",
        "Datetime": "timestamp",
    }.get(c["kind"], "text")


def load(home: Path, gen: str, columns: list, table: list, tick) -> None:
    """Provision an empty schema then bulk load in a single writer transaction."""
    s = schema(gen)
    with session(home, "postgres") as cur:
        cur.execute(sql.SQL("CREATE SCHEMA {} AUTHORIZATION loader").format(s))
    with session(home, "loader") as cur:
        fields = sql.SQL(",").join(
            sql.SQL("{} {}").format(sql.Identifier("c" + str(i)), sql.SQL(dtype(c)))
            for i, c in enumerate(columns)
            if public(c)
        )
        cur.execute(
            sql.SQL("CREATE TABLE {}.records (lineage integer PRIMARY KEY,{})").format(
                s, fields
            )
        )
        for i in range(0, len(table), 1000):
            tick()
            execute_values(
                cur,
                sql.SQL("INSERT INTO {}.records VALUES %s").format(s),
                table[i : i + 1000],
                page_size=1000,
            )
        cur.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO reader").format(s))
        cur.execute(sql.SQL("GRANT SELECT ON {}.records TO reader").format(s))


def verify(home: Path, gen: str, columns: list, table: list, tick) -> None:
    """Independent analyst readback in bounded lineage order."""
    with session(home, "reader") as cur:
        cur.execute(
            "SELECT column_name,data_type FROM information_schema.columns WHERE table_schema=%s AND table_name='records' ORDER BY ordinal_position",
            ("g" + token(gen),),
        )
        check(
            cur.fetchall()
            == [("lineage", "integer")]
            + [
                (
                    "c" + str(i),
                    dtype(c)
                    if dtype(c) != "timestamp"
                    else "timestamp without time zone",
                )
                for i, c in enumerate(columns)
                if public(c)
            ]
        )
        offset = last = 0
        while True:
            tick()
            cur.execute(
                sql.SQL(
                    "SELECT * FROM {}.records WHERE lineage>%s ORDER BY lineage LIMIT 1000"
                ).format(schema(gen)),
                (last,),
            )
            batch = cur.fetchall()
            if not batch:
                break
            for r in batch:
                check(
                    offset < len(table)
                    and r[0] == table[offset][0]
                    and all(
                        (
                            (
                                a == Decimal(b)
                                if isinstance(a, Decimal)
                                else str(a) == str(b)
                            )
                            if a is not None and b is not None
                            else a is b
                        )
                        for a, b in zip(r[1:], table[offset][1:], strict=True)
                    ),
                    "Database value mismatch",
                )
                last = r[0]
                offset += 1
        check(offset == len(table), "Database count mismatch")


def query(home: Path, gen: str, cols: list, index: int, mode: str, last: int) -> dict:
    """Bounded templates. Headers never become SQL identifiers."""
    check(0 <= index < len(cols) and public(cols[index]) and 0 <= last <= 200000)
    col = sql.Identifier(f"c{index}")
    templates = {
        "Rows": "SELECT * FROM {0}.records WHERE lineage>%s ORDER BY lineage LIMIT 25",
        "Counts": "SELECT count(*),count(*)-count({1}) FROM {0}.records",
    }
    if cols[index]["role"] == "Category":
        templates["Frequency"] = (
            "SELECT {1},count(*) FROM {0}.records GROUP BY 1 ORDER BY 2 DESC,1 LIMIT 25"
        )
    if cols[index]["role"] == "Time":
        templates["Monthly"] = (
            "SELECT date_trunc('month',{1}),count(*) FROM {0}.records GROUP BY 1 ORDER BY 1 LIMIT 25"
        )
    if cols[index]["role"] in ("Measure", "Currency"):
        templates["Summary"] = "SELECT min({1}),max({1}),avg({1}) FROM {0}.records"
    check(mode in templates, "Choose a compatible SQL summary")
    with session(home, "reader") as cur:
        cur.execute(
            sql.SQL(templates[mode]).format(schema(gen), col),
            (last,) if mode == "Rows" else (),
        )
        names = (
            ["Row"] + [c["label"] for c in cols if public(c)]
            if mode == "Rows"
            else [d.name for d in cur.description]
        )
        if mode == "Counts":
            names = ["Records", "Missing"]
        result = cur.fetchall()
    return {
        "headers": names,
        "rows": [["∅" if x is None else str(x)[:120] for x in row] for row in result],
        "last": result[-1][0] if mode == "Rows" and result else 0,
    }
