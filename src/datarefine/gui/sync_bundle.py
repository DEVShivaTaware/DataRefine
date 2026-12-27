"""Construct one coherent, fully checked generation before any GUI mutation."""

import json
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

from datarefine.config import load_database_settings
from datarefine.database.connection import transaction
from datarefine.generation import analyst_for
from datarefine.gui.business_views import load_business
from datarefine.gui.catalog import inspect_db
from datarefine.gui.clean_views import clean_snapshot
from datarefine.gui.library import RUN, inventory
from datarefine.gui.profile_views import profile_snapshot
from datarefine.gui.reports import _read
from datarefine.gui.snapshot import snapshot
from datarefine.pipeline_events import summary
from datarefine.pipeline_publication import SUPPLEMENT, checked
from datarefine.pipeline_state import OUTPUT_PATHS, sha256_file
from datarefine.sync_engine import require


def verify(root: Path, entry: dict) -> dict:
    """Check all expected files, actual load totals and each desktop adapter."""
    raw = _read(root, RUN)
    run = json.loads(raw)
    record = summary(run)
    require(root.name == entry["id"])
    if "outcome" in entry:
        require(
            entry["outcome"] == "Updated"
            and entry["processing"] == run["pipeline_run_id"]
            and entry["load"] == run["database_loading_run_id"]
            and entry["reconciliation"] == run["financial_reconciliation_status"]
        )
    require(
        record["verified"]
        and run["source_sha256"] == entry["source"]
        and run["input_record_count"] == entry["rows"]
    )
    expected = {p for names in OUTPUT_PATHS.values() for p in names} | {SUPPLEMENT}
    hashes = {p: v for s in run["stages"] for p, v in s["output_artifacts"].items()}
    for name in expected:
        require(sha256_file(checked(root, name)) == hashes[name])
    require(
        hashes["data/raw/online_retail_ii.csv"] == entry["source"]
        and hashes["data/processed/cleaned_retail.csv"] == run["processed_sha256"]
    )
    database = inspect_db(root, "db", {}, lambda _: None)
    require(not database.get("stale") and database["processing"] == record["id"])
    with transaction(analyst_for(root, load_database_settings()), "analyst") as conn:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT count(*),sum(line_amount),count(*) FILTER (WHERE pipeline_run_id<>%s) FROM datarefine.transaction_items",
                (database["load"],),
            )
            n, signed, other = cur.fetchone()
    evidence = json.loads(_read(root, "quality/database_reconciliation.json"))
    require(
        not other
        and database["load"] == run["database_loading_run_id"]
        and ("signed" not in entry or str(signed) == entry["signed"])
        and n == run["loaded_record_count"]
        and signed == Decimal(evidence["database_financial"]["signed"])
    )
    info = snapshot(root)
    info["payload"] = quote(json.dumps(info.pop("months")), safe="")
    info["online"] = True
    providers = (profile_snapshot(root), clean_snapshot(root), load_business(root))
    books = inventory(root)
    require(
        books["version"] == entry["manifest"]
        and all(
            item["status"] == "Verified"
            for item in books["items"]
            if "reports/" + item["key"] in expected
        )
    )
    require(_read(root, RUN) == raw)
    return {
        "root": root,
        "run": run,
        "signed": str(signed),
        "record": record,
        "overview": info,
        "db": database,
        "books": books,
        "providers": providers,
    }
