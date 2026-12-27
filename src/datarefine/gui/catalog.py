"""Retail catalog and bounded analyst queries for the native database browser."""

import hashlib
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from datarefine.analysis.query_runner import OUTPUTS, QUERIES, SCHEMAS, approved_query
from datarefine.config import load_database_settings
from datarefine.database.connection import transaction
from datarefine.generation import analyst_for
from datarefine.gui.explore import identity
from datarefine.gui.reports import _read

TABLES = {
    "customers": "Identifiable customers • aggregate only",
    "invoices": "Invoice headers and country",
    "products": "Stock codes and administrative flags",
    "transaction_items": "Individual transaction lines • GBP",
    "pipeline_runs": "Load history • summary only",
}
PUBLIC = {
    "invoices": ("invoice_number", "country", "has_cancellation_prefix"),
    "products": ("stock_code", "is_administrative_candidate"),
    "transaction_items": (
        "source_row_number",
        "invoice_number",
        "stock_code",
        "invoice_date",
        "quantity",
        "unit_price",
        "line_amount",
        "transaction_type",
    ),
}
QUESTIONS = [
    "How do gross purchases and cancellations vary by month?",
    "Which countries contribute most to gross candidate sales?",
    "Which stock codes rank highest by gross value?",
    "How concentrated is gross value across buyer rank bands?",
    "How fast are comparable months growing?",
    "Which products have high cancellation units relative to purchases? Minimum 100 units sold.",
    "How do recency, frequency and spend divide buyers into segments?",
    "How many stock codes account for half, 80% or 90% of gross value?",
]
# SHA-256 over reviewed UTF-8 definitions with normalized newlines.
PINS = dict(
    zip(
        QUERIES,
        [
            "02314fd20d5dd418379821c99192287255982ab26de4afaae3b37cd7a407cf47",
            "5fb24b39816b18b506405fcbf0e1b3f66d03f21f3136af3ed739bf9a72e8dde3",
            "23b33f0ecc993a425cb0a310db552325ccf58582a9cbc26bc1df83a84c797d93",
            "432a8775b0857759f6a64549f0c5317a9994703bae09ace3c1b7af5a012e7117",
            "449c638f171e128f52471ae90c7497c6c5441b7f351a59464201fe8b00b186a9",
            "03e1fda5ca7a95033d61000ce0eb13ceb87f0467bdcf5a47fa13567db2068ee0",
            "36906ec0d1e3731722d0f8bff775428feb607a3991fc9c3a21d0c58ae6391251",
            "b498bc3705ffb5d6d3020c98a4edc76107acf6551b0978072f099d38b776d3f6",
        ],
        strict=True,
    )
)


def template(root: Path, key: str) -> str:
    """Reject changed SQL even under an approved filename."""
    if key not in PINS:
        raise ValueError
    path = root / "sql" / "analysis" / (key + ".sql")
    if path.stat().st_size > 64000 or path.resolve() != path.absolute():
        raise ValueError
    sql = approved_query(root, key)
    if hashlib.sha256(sql.encode()).hexdigest() != PINS[key]:
        raise ValueError
    return sql


def columns(cur, expected: tuple, limit: int) -> list:
    """Fail closed on unexpected projections or cardinality."""
    if tuple(c[0] for c in cur.description) != expected:
        raise ValueError
    rows = cur.fetchmany(limit + 1)
    if len(rows) > limit:
        raise ValueError
    return rows


def safe(x: object) -> str:
    """Keep record-sized keys and control text out of the view."""
    s = "" if x is None else str(x)
    if len(s) > 512 or re.search(
        r"[a-fA-F0-9]{64}|[\x00-\x1f]|://|password\s*=", s, re.IGNORECASE
    ):
        raise ValueError
    return s


def grid(cur, fields: tuple, n: int) -> dict:
    """Serialize only explicitly projected fields, retaining Decimal precision."""
    records = columns(cur, fields, n + 1)
    return {
        "headers": list(fields),
        "rows": [[safe(v) for v in row] for row in records[:n]],
        "more": len(records) > n,
    }


def preview(cur, table: str, term: str, reverse: bool, page: int, run: str) -> dict:
    """Use fixed key order and a hard offset ceiling for shallow inspection."""
    fields = PUBLIC[table]
    if (
        type(page) is not int
        or not 0 <= page < 40
        or len(term) > 64
        or type(reverse) is not bool
    ):
        raise ValueError
    args = []
    filters = []
    if table == "transaction_items":
        filters.append("pipeline_run_id=%s")
        args.append(run)
    if term:
        filters.append(
            "position(lower(%s) in lower(concat_ws(' ', " + ",".join(fields) + "))) > 0"
        )
        args.append(term)
    where = " WHERE " + " AND ".join(filters) if filters else ""
    # All identifiers come exclusively from PUBLIC.
    order = " DESC" if reverse else " ASC"
    cur.execute(
        "SELECT "
        + ",".join(fields)
        + " FROM datarefine."
        + table
        + where
        + " ORDER BY "
        + fields[0]
        + order
        + " LIMIT 26 OFFSET %s",
        [*args, page * 25],
    )
    result = grid(cur, fields, 25)
    result["more"] &= page < 39
    return result


def metadata(cur) -> dict:
    """Restrict catalogs to the five approved relations and validated FK edges."""
    cur.execute(
        "SELECT current_database()::text,current_setting('server_version'),pg_database_size(current_database()),current_setting('transaction_read_only')"
    )
    name, version, size, ro = cur.fetchone()
    if ro != "on":
        raise ValueError
    data = {
        "name": safe(name),
        "version": safe(version).split()[0],
        "size": size,
        "schema": "datarefine",
        "tables": [],
        "edges": [],
        "indexes": 0,
        "constraints": 0,
    }
    for table, note in TABLES.items():
        ref = "datarefine." + table
        cur.execute(
            """SELECT reltuples::bigint,pg_table_size(oid),pg_indexes_size(oid),pg_total_relation_size(oid),
        has_table_privilege(oid,'SELECT'),has_table_privilege(oid,'INSERT,UPDATE,DELETE,TRUNCATE')
        FROM pg_class WHERE oid=%s::regclass AND relkind='r'""",
            (ref,),
        )
        estimate, heap, index, total, read, write = cur.fetchone()
        if not read or write:
            raise ValueError
        cur.execute(
            """SELECT attname AS field,format_type(atttypid,atttypmod) AS kind,attnotnull AS required
        FROM pg_attribute WHERE attrelid=%s::regclass AND attnum>0 AND NOT attisdropped ORDER BY attnum LIMIT 101""",
            (ref,),
        )
        fields = [
            {"name": safe(k), "kind": safe(t), "nullable": not r, "key": ""}
            for k, t, r in columns(cur, ("field", "kind", "required"), 100)
        ]
        cur.execute(
            """SELECT indexdef FROM pg_indexes WHERE schemaname='datarefine' AND tablename=%s ORDER BY indexname LIMIT 101""",
            (table,),
        )
        indexes = [safe(r[0]) for r in columns(cur, ("indexdef",), 100)]
        cur.execute(
            """SELECT c.conname AS label,c.contype AS category,pg_get_constraintdef(c.oid) AS definition,
        a.attname AS local,b.relname AS target,f.attname AS remote,c.convalidated AS valid
        FROM pg_constraint c LEFT JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=c.conkey[1]
        LEFT JOIN pg_class b ON b.oid=c.confrelid AND b.relnamespace='datarefine'::regnamespace
        LEFT JOIN pg_attribute f ON f.attrelid=b.oid AND f.attnum=c.confkey[1]
        WHERE c.conrelid=%s::regclass ORDER BY c.contype DESC,c.conname LIMIT 101""",
            (ref,),
        )
        constraints = []
        for label, cat, definition, local, target, remote, valid in columns(
            cur,
            ("label", "category", "definition", "local", "target", "remote", "valid"),
            100,
        ):
            constraints.append(safe(label) + "   ·   " + safe(definition))
            if cat in ("p", "f"):
                field = next(x for x in fields if x["name"] == local)
                field["key"] = "PK" if cat == "p" else "FK"
                if cat == "f" and target in TABLES and valid:
                    data["edges"].append(
                        {
                            "child": table,
                            "parent": target,
                            "field": safe(local),
                            "remote": safe(remote),
                            "ratio": "0..1" if field["nullable"] else "1",
                        }
                    )
        data["tables"].append(
            {
                "name": table,
                "note": note,
                "estimate": estimate,
                "heap": heap,
                "indexBytes": index,
                "total": total,
                "fields": fields,
                "indexes": indexes,
                "constraints": constraints,
                "public": table in PUBLIC,
            }
        )
        data["indexes"] += len(indexes)
        data["constraints"] += len(constraints)
    return data


def inspect_db(root: Path, job: str, args: dict, attach: Callable) -> dict:
    """Inspect a single repeatable snapshot, refusing stale row or SQL reads."""
    with transaction(analyst_for(root,load_database_settings()), "analyst") as conn:
        conn.set_session(readonly=True, isolation_level="REPEATABLE READ")
        attach(conn)
        with conn.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout='20s'")
            cur.execute("SET LOCAL search_path=pg_catalog")
            cur.execute("""SELECT run_id,processed_checksum,source_checksum,audit_run_id,loaded_row_count,signed_line_amount
            FROM datarefine.pipeline_runs WHERE status='completed' ORDER BY completed_at DESC,run_id LIMIT 1""")
            live = cur.fetchone()
            result = metadata(cur) if job == "db" else {}
            try:
                raw = _read(root, "pipeline/pipeline_run_summary.json")
                run = json.loads(raw)
                db = identity(root)
                amount = Decimal(db["database_financial"]["signed"])
                if (
                    live
                    != (
                        db["run_id"],
                        db["processed_sha256"],
                        db["source_sha256"],
                        db["audit_run_id"],
                        db["database_rows"],
                        amount,
                    )
                    or run["source_sha256"] != db["source_sha256"]
                    or Decimal(db["financial_difference"]) != 0
                    or Decimal(db["expected_financial"]["signed"]) != amount
                    or db["expected_rows"] != live[4]
                    or run["processed_record_count"] != live[4]
                    or run["component_run_ids"]["audit"] != live[3]
                    or run["component_run_ids"]["database_load"] != live[0]
                    or not re.fullmatch("[a-f0-9]{64}", live[2])
                    or not re.fullmatch("[a-f0-9]{32}", run["pipeline_run_id"])
                    or not re.fullmatch("[a-f0-9]{64}", live[1])
                    or not re.fullmatch("[a-f0-9]{32}", live[0])
                    or raw != _read(root, "pipeline/pipeline_run_summary.json")
                ):
                    raise ValueError
                if job == "db":
                    result.update(
                        load=live[0],
                        processing=run["pipeline_run_id"],
                        dataset=live[1],
                        verified=safe(run["completed_at_utc"]),
                        facts=[
                            ["Raw records", f"{run['input_record_count']:,}"],
                            ["Processed", f"{run['processed_record_count']:,}"],
                            ["Loaded", f"{live[4]:,}"],
                            [
                                "Retention",
                                f"{100 * live[4] / run['input_record_count']:.2f}%",
                            ],
                            ["Signed amount", f"£{amount:,.3f}"],
                            [
                                "Difference",
                                f"£{Decimal(db['financial_difference']):,.3f}",
                            ],
                        ],
                    )
                    for item in result["tables"]:
                        item["verified"] = (
                            f"{db['database_table_counts'][item['name']]:,}"
                        )
            except (
                ValueError,
                KeyError,
                TypeError,
                OSError,
                RuntimeError,
                ArithmeticError,
            ):
                if job != "db":
                    raise
                result.update(
                    stale=True,
                    load=safe(live[0])
                    if live and re.fullmatch("[a-f0-9]{32}", live[0])
                    else "Unavailable",
                )
            if job == "db":
                result.update(
                    time=datetime.now(UTC).strftime("%H:%M:%S UTC"),
                    queries=[
                        {
                            "key": k,
                            "title": OUTPUTS[k][:-4].replace("_", " ").title(),
                            "question": q,
                            "sql": template(root, k),
                        }
                        for k, q in zip(QUERIES, QUESTIONS, strict=True)
                    ],
                )
                return result
            if args["load"] != live[0] or args["processing"] != run["pipeline_run_id"]:
                raise ValueError
            if job == "rows":
                result = preview(
                    cur,
                    args["table"],
                    args["term"],
                    args["reverse"],
                    args["page"],
                    live[0],
                )
                if _read(root, "pipeline/pipeline_run_summary.json") != raw:
                    raise ValueError
                return result
            if job != "sql":
                raise ValueError
            key = args["key"]
            sql = template(root, key)
            cur.execute(
                sql.rstrip()[:-1] + "\nLIMIT 101",
                {"top_n": None, "min_sales_units": 100},
            )
            result = grid(cur, SCHEMAS[key], 100)
            if _read(root, "pipeline/pipeline_run_summary.json") != raw:
                raise ValueError
            return result
