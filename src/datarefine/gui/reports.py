"""Read a bounded monthly snapshot without opening a database connection."""

import csv
import hashlib
import io
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from datarefine.analysis.query_runner import OUTPUTS, QUERIES, SCHEMAS
from datarefine.currency import CURRENCY


def _read(root: Path, name: str) -> bytes:
    """Accept only regular report files below the project report directory."""
    relative = Path(name)
    if relative.anchor or ".." in relative.parts or ":" in name or "\\" in name:
        raise ValueError("Invalid report path")
    path = root
    for part in ("reports", *Path(name).parts):
        path /= part
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("Unexpected link")
    if not path.exists():
        raise FileNotFoundError
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Invalid report")
    with path.open("rb") as stream:
        data = stream.read(512_001)
    if len(data) > 512_000:
        raise ValueError("Report too large")
    return data


def monthly(root: Path) -> list[tuple[str, float, float]]:
    """Check manifest, CSV identity, chronology and exact gross/net totals."""
    name = OUTPUTS[QUERIES[0]]
    summary = _read(root, "analysis/analysis_summary.json")
    manifest = json.loads(_read(root, "charts/visualization_manifest.json"))
    report = json.loads(summary)
    data = _read(root, "analysis/" + name)
    digest = hashlib.sha256(data).hexdigest()
    if (report["validation_status"] != "passed"
            or manifest.get("currency") != CURRENCY
            or hashlib.sha256(summary).hexdigest() != manifest["analysis_run_id"]
            or report["analytical_csv_sha256"][name] != digest
            or manifest["analytical_input_sha256"][name] != digest):
        raise ValueError("Report identity mismatch")
    return parse_months(data, report)


def parse_months(data: bytes, report: dict) -> list[tuple[str, float, float]]:
    """Validate one contiguous monthly series against its exact bridge."""
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig")), strict=True)
    if tuple(rows.fieldnames or ()) != SCHEMAS[QUERIES[0]]:
        raise ValueError("Unexpected schema")
    fields = ("gross_candidate_sales", "cancellation_value", "net_candidate_sales")
    totals = [Decimal(0)] * 3
    points = []
    previous = None
    for row in rows:
        day = date.fromisoformat(row["month_start"])
        index = day.year * 12 + day.month
        if (day.day != 1 or (previous is not None and index != previous + 1)
                or len(points) >= 120 or None in row or None in row.values()
                or any(not re.fullmatch(r"-?[0-9]{1,15}(?:\.[0-9]{1,3})?", row[k])
                       for k in fields)):
            raise ValueError("Invalid month")
        if row["is_partial_month"] not in ("True", "False"):
            raise ValueError("Invalid period")
        previous = index
        gross, cancel, net = (Decimal(row[k]) for k in fields)
        if min(gross, cancel) < 0 or gross - cancel != net:
            raise ValueError("Invalid amount")
        for i, amount in enumerate((gross, cancel, net)):
            totals[i] += amount
        points.append((day.isoformat()[:7], float(gross), float(net)))
    if not points or totals != [Decimal(report["financial_bridge"][k]) for k in fields]:
        raise ValueError("Invalid totals")
    return points
