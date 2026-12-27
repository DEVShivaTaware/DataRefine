"""Read-only keyset access to the audited transaction population."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from datarefine.config import load_database_settings
from datarefine.database.connection import transaction
from datarefine.generation import analyst_for
from datarefine.gui.reports import _read

FIELDS = (
    "t.invoice_number",
    "t.stock_code",
    "t.description",
    "t.quantity",
    "t.unit_price",
    "t.line_amount",
    "t.invoice_date",
    "i.country",
    "t.transaction_type",
    "t.source_row_number",
)
FLAGS = (
    "missing_description",
    "description_imputed",
    "is_exact_duplicate",
    "is_quantity_outlier",
    "is_price_outlier",
    "has_negative_quantity",
    "has_zero_price",
    "has_negative_price",
    "is_placeholder_description",
    "is_administrative_candidate",
    "has_zero_quantity",
    "has_cancellation_prefix",
)
TYPES = (
    "sale_candidate",
    "cancellation_candidate",
    "non_cancellation_negative_quantity",
    "zero_price_event",
    "negative_price_adjustment",
    "zero_quantity_event",
    "ambiguous_event",
)
TEXT = {
    "invoice": FIELDS[0],
    "stock": FIELDS[1],
    "description": FIELDS[2],
    "country": FIELDS[7],
}
SOURCE = " FROM datarefine.transaction_items t JOIN datarefine.invoices i USING(invoice_number)"
COLUMNS = ", ".join((*FIELDS, *("t." + name for name in FLAGS)))
SORT = {i: field for i, field in enumerate(FIELDS)}
SORT[2] = "COALESCE(t.description,'')"


class Invalid(ValueError):
    """Invalid user controls."""


class Mismatch(ValueError):
    """Reports and database do not identify the same load."""


def conditions(filters: dict) -> tuple[list[str], list]:
    """Use exact codes, literal substring matching and inclusive calendar dates."""
    clauses, args = [], []
    if type(filters) is not dict or set(filters) - set(TEXT) - {
        "search",
        "start",
        "end",
        "kind",
        "flags",
    }:
        raise Invalid
    bounds = {}
    for key, value in filters.items():
        if key == "flags":
            if (
                type(value) is not list
                or len(value) > 8
                or any(x not in FLAGS[:8] for x in value)
            ):
                raise Invalid
            clauses.extend("t." + x for x in value)
            continue
        if type(value) is not str or len(value) > 96 or not value.isprintable():
            raise Invalid
        value = value.strip()
        if not value:
            continue
        if key in ("start", "end"):
            try:
                day = date.fromisoformat(value)
                if day.isoformat() != value:
                    raise Invalid
                bounds[key] = day
                clauses.append(
                    "t.invoice_date >= %s" if key == "start" else "t.invoice_date < %s"
                )
                args.append(day if key == "start" else day + timedelta(days=1))
            except (ValueError, OverflowError):
                raise Invalid from None
        elif key == "kind":
            if value not in TYPES:
                raise Invalid
            clauses.append("t.transaction_type = %s")
            args.append(value)
        elif key in ("invoice", "stock"):
            clauses.append(TEXT[key] + " = %s")
            args.append(value)
        else:
            cols = list(TEXT.values()) if key == "search" else [TEXT[key]]
            clauses.append(
                "("
                + " OR ".join(
                    "strpos(lower(" + col + "),lower(%s)) > 0" for col in cols
                )
                + ")"
            )
            args.extend([value] * len(cols))
    if bounds.get("start", date.min) > bounds.get("end", date.max):
        raise Invalid
    return clauses, args


@dataclass(frozen=True)
class Request:
    """A page specification with no SQL fragments from the caller."""

    filters: dict
    sort: int = 9
    descending: bool = False
    size: int = 50

    def __post_init__(self) -> None:
        if (
            type(self.sort) is not int
            or self.sort not in SORT
            or type(self.size) is not int
            or self.size not in (25, 50, 100)
            or type(self.descending) is not bool
        ):
            raise Invalid
        conditions(self.filters)


@dataclass
class Page:
    """Only the last bounded page is retained for navigation and export."""

    request: Request
    run: str
    total: int
    matches: int
    number: int
    rows: list[tuple]


def statement(
    req: Request, run: str, anchor: tuple | None = None, back: bool = False
) -> tuple[str, list]:
    """Build a forward or reverse seek with a unique run-local tie breaker."""
    clauses, args = conditions(req.filters)
    clauses.insert(0, "t.pipeline_run_id = %s")
    args.insert(0, run)
    desc = req.descending != back
    order = " DESC" if desc else " ASC"
    keys = [SORT[req.sort]]
    if req.sort != 9:
        keys.append(FIELDS[9])
    if anchor:
        values = [anchor[req.sort] if anchor[req.sort] is not None else ""]
        if req.sort != 9:
            values.append(anchor[9])
        clauses.append(
            "("
            + ",".join(keys)
            + ")"
            + (" < " if desc else " > ")
            + "("
            + ",".join(["%s"] * len(keys))
            + ")"
        )
        args.extend(values)
    sql = "SELECT " + COLUMNS + SOURCE + " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY " + ", ".join(k + order for k in keys) + " LIMIT %s"
    return sql, [*args, req.size]


def identity(root: Path) -> dict:
    """Match the bounded reconciliation report to the successful orchestration."""
    run = json.loads(_read(root, "pipeline/pipeline_run_summary.json"))
    name = "quality/database_reconciliation.json"
    raw = _read(root, name)
    db = json.loads(raw)
    if not (
        run["status"] == "completed"
        and db["status"] == "passed"
        and run["artifact_validation_status"] == "passed"
        and run["financial_reconciliation_status"] == "passed"
        and run["database_loading_run_id"] == db["run_id"]
        and run["processed_sha256"] == db["processed_sha256"]
        and run["loaded_record_count"] == db["database_rows"]
        and any(
            s["output_artifacts"].get("reports/" + name)
            == hashlib.sha256(raw).hexdigest()
            for s in run["stages"]
        )
    ):
        raise Mismatch
    return db


def fetch(root: Path, req: Request, prior: Page | None = None, step: int = 0) -> Page:
    """Count and read in one read-only snapshot. Reuse counts only within a load."""
    if (
        step not in (-1, 0, 1)
        or step
        and (
            not prior
            or prior.request != req
            or not prior.rows
            or prior.number + step < 1
            or step == 1
            and prior.number * req.size >= prior.matches
        )
    ):
        raise Invalid
    try:
        db = identity(root)
    except (OSError, ValueError, KeyError, TypeError):
        raise Mismatch from None
    run = db["run_id"]
    total = db["database_rows"]
    if step and prior.run != run:
        raise Mismatch
    with transaction(analyst_for(root,load_database_settings()), "analyst") as conn:
        conn.set_session(readonly=True, isolation_level="REPEATABLE READ")
        with conn.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout = '10s'")
            cur.execute(
                "SELECT processed_checksum,audit_run_id,loaded_row_count FROM datarefine.pipeline_runs WHERE run_id=%s AND status='completed'",
                (run,),
            )
            if cur.fetchone() != (db["processed_sha256"], db["audit_run_id"], total):
                raise Mismatch
            clauses, args = conditions(req.filters)
            matches = prior.matches if step else total
            if clauses and not step:
                cur.execute(
                    "SELECT count(*)"
                    + SOURCE
                    + " WHERE t.pipeline_run_id=%s AND "
                    + " AND ".join(clauses),
                    [run, *args],
                )
                matches = cur.fetchone()[0]
            anchor = prior.rows[0 if step < 0 else -1] if step else None
            rows = []
            if matches:
                cur.execute(*statement(req, run, anchor, step < 0))
                rows = cur.fetchall()
    if step < 0:
        rows.reverse()
    number = prior.number + step if step else 1
    if len(rows) != min(req.size, matches - (number - 1) * req.size):
        raise Mismatch
    return Page(req, run, total, matches, number, rows)


def display(row: tuple) -> list[str]:
    """Serialize only approved fields and reject unexpected identifier-like text."""
    cells = [str(x) if x is not None else "" for x in row[:10]]
    if len(row) != 10 + len(FLAGS) or any(
        len(s) > 256 or re.search("[0-9a-fA-F]{64}", s) for s in cells
    ):
        raise Mismatch
    return cells
