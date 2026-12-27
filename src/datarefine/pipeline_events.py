"""Versioned, closed-vocabulary CLI event stream and aggregate history."""

import argparse
import json
import math
import os
import re
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from datarefine import pipeline as engine
from datarefine.gui.reports import _read
from datarefine.pipeline_models import STAGES
from datarefine.pipeline_publication import checked
from datarefine.pipeline_state import inspection

KEYS = tuple(s.key for s in STAGES)
CHECKS = (
    "Python",
    "Virtual environment",
    "Dependencies",
    "Project configuration",
    "HMAC configuration",
    "Database configuration",
    "Required directories",
    "Disk space",
    "Source dataset",
    "Docker CLI",
    "Docker Compose and engine",
    "PostgreSQL and roles",
    "Execution lock",
)
OPS = {
    "run": ["run"],
    "dry": ["run", "--dry-run"],
    "doctor": ["doctor"],
    "status": ["status"],
}
LIMIT = 2048
HISTORY = "logs/monitor-history.json"
STATES = ("completed", "reused", "failed", "cancelled", "blocked")


def require(condition: object) -> None:
    """Reject unrecognized content without echoing any bytes."""
    if not condition:
        raise ValueError("Invalid event")


def timestamp(value: str) -> str:
    """Only accept UTC ISO datetimes in the wire representation."""
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?\+00:00", value))
    datetime.fromisoformat(value)
    return value


def seconds(value: float) -> float:
    """Check elapsed intervals before making them available to Qt."""
    require(
        type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 604800
    )
    return value


def summary(report: dict) -> dict:
    """Only project verified scalar identities and aggregate stage outcomes."""
    item = {
        "id": report["pipeline_run_id"],
        "start": report["started_at_utc"],
        "end": report["completed_at_utc"],
        "result": report["status"],
        "duration": report["duration_seconds"],
        "source": report.get("source_sha256") or "",
        "states": [s["status"] for s in report["stages"]],
        "verified": report["artifact_validation_status"] == "passed",
    }
    require([s["key"] for s in report["stages"]] == list(KEYS))
    return validate_row(item)


def validate_row(item: dict) -> dict:
    """Validate history even when it was written by another process."""
    require(
        type(item) is dict
        and set(item)
        == {"id", "start", "end", "result", "duration", "source", "states", "verified"}
    )
    require(
        re.fullmatch("[0-9a-f]{32}", item["id"])
        and re.fullmatch("(?:[0-9a-f]{64})?", item["source"])
    )
    require(
        datetime.fromisoformat(timestamp(item["start"]))
        <= datetime.fromisoformat(timestamp(item["end"]))
    )
    seconds(item["duration"])
    states = item["states"]
    require(
        type(states) is list
        and len(states) == len(KEYS)
        and all(s in STATES for s in states)
    )
    result = item["result"]
    require(
        result in ("completed", "failed", "cancelled")
        and item["verified"] is (result == "completed")
    )
    if result == "completed":
        require(
            all(s in STATES[:2] for s in states)
            and states[-1] == "completed"
            and item["source"]
        )
    else:
        require(
            result in states
            and all(s in STATES[:2] for s in states[: states.index(result)])
            and all(s == "blocked" for s in states[states.index(result) + 1 :])
        )
    return item


def history(root: Path) -> list:
    """Read a bounded journal and include the legacy latest-success record."""
    path = checked(root, HISTORY)
    rows = []
    if path.is_file():
        with path.open("rb") as stream:
            data = stream.read(32769)
        require(len(data) <= 32768)
        rows = json.loads(data)
        require(type(rows) is list and len(rows) <= 20)
        for row in rows:
            validate_row(row)
    try:
        last = summary(json.loads(_read(root, "pipeline/pipeline_run_summary.json")))
        if all(r["id"] != last["id"] for r in rows):
            rows.append(last)
    except FileNotFoundError:
        pass
    return sorted(rows, key=lambda r: r["end"], reverse=True)[:20]


def remember(root: Path, report: dict, prior: list | None = None) -> None:
    """Persist only compact, allowlisted history while the engine owns the lock."""
    row = summary(report)
    rows = history(root) if prior is None else prior
    engine._write_json(
        checked(root, HISTORY), [row, *[r for r in rows if r["id"] != row["id"]]][:20]
    )


class Decoder:
    """Enforce operation-specific transitions, identity, ordering and bounds."""

    def __init__(self, op: str):
        self.op = op
        self.run = ""
        self.seq = self.index = 0
        self.active = self.stopped = self.done = False
        self.elapsed = 0.0
        self.checks = set()
        self.outcome = ""
        self.blocked = False
        self.states = []

    def accept(self, line: bytes) -> dict:
        """Decode exactly one bounded JSON object or reject this stream."""
        require(0 < len(line) <= LIMIT and not self.done)

        def unique(pairs: list) -> dict:
            require(len(dict(pairs)) == len(pairs))
            return dict(pairs)

        e = json.loads(line, object_pairs_hook=unique)
        require(
            type(e) is dict
            and set(e)
            == {
                "v",
                "run",
                "seq",
                "at",
                "elapsed",
                "kind",
                "key",
                "state",
                "duration",
                "rows",
                "record",
            }
        )
        require(
            type(e["v"]) is int
            and e["v"] == 1
            and type(e["seq"]) is int
            and e["seq"] == self.seq + 1 <= 96
        )
        require(
            re.fullmatch("[a-f0-9]{32}", e["run"])
            and (not self.run or self.run == e["run"])
        )
        timestamp(e["at"])
        require(seconds(e["elapsed"]) >= self.elapsed)
        require(seconds(e["duration"]) <= e["elapsed"] + 0.01)
        k, key, s = e["kind"], e["key"], e["state"]
        require(all(type(x) is str for x in (k, key, s)))
        require(type(e["rows"]) is int and 0 <= e["rows"] <= 2**53 - 1)
        require(
            not e["rows"]
            or (
                k == "stage"
                and s in STATES[:2]
                and key in ("raw_validation", "database_load")
            )
        )
        require(not e["duration"] or k == "stage" and s in STATES[:4])
        require(e["record"] is None or k == "history")
        if not self.seq:
            require((k, key, s) == ("start", "", self.op))
        elif k == "history":
            require(
                not key
                and not s
                and validate_row(e["record"])
                and (
                    (
                        not self.index
                        and not self.checks
                        and e["record"]["id"] != self.run
                    )
                    or (
                        self.index == len(KEYS)
                        and e["record"]["id"] == self.run
                        and e["record"]["states"] == self.states
                    )
                )
                and not self.active
            )
        elif k == "check":
            require(
                (
                    key in CHECKS
                    and self.op != "run"
                    or key == "History"
                    and s == "warning"
                )
                and key not in self.checks
                and s in ("passed", "warning", "blocked")
                and not self.index
            )
            self.checks.add(key)
            self.blocked |= s == "blocked"
        elif k in ("stage", "plan"):
            require(self.index < len(KEYS) and key == KEYS[self.index])
            if k == "plan":
                require(
                    self.op in ("dry", "status")
                    and s in ("reuse", "execute", "validate", "blocked")
                )
                self.blocked |= s == "blocked"
            else:
                require(self.op == "run")
                if self.stopped:
                    require(s == "blocked")
                elif self.active:
                    require(
                        s in STATES[:3]
                        or s == "cancelled"
                        and key == "final_verification"
                    )
                    self.active = False
                else:
                    require(s in ("running", "cancelled"))
                    self.active = s == "running"
                if not self.active:
                    require(
                        s != "reused"
                        or key
                        not in ("environment", "raw_validation", "final_verification")
                    )
                    self.states.append(s)
                if s in ("failed", "cancelled"):
                    self.outcome = s
                    self.stopped = True
            self.index += int(not self.active)
        elif k == "end":
            require(
                not key
                and s
                in ("completed", "failed", "cancelled", "locked", "error", "attention")
            )
            if s not in ("locked", "error"):
                require(
                    not self.active and (self.op == "doctor" or self.index == len(KEYS))
                )
                if self.op in ("doctor", "dry", "status"):
                    require(self.checks.issuperset(CHECKS))
                require(
                    s
                    == (self.outcome or ("attention" if self.blocked else "completed"))
                )
            self.done = True
        else:
            raise ValueError("Unknown event")
        self.seq, self.run, self.elapsed = e["seq"], e["run"], e["elapsed"]
        return e


def execute(args: argparse.Namespace) -> int:
    """Adapt fixed CLI operations to JSONL. No stdout from child scripts is relayed."""
    op = "dry" if getattr(args, "dry_run", False) else args.command
    started = time.monotonic()
    run = uuid.uuid4().hex
    seq = 0
    stop = threading.Event()

    def send(
        kind: str,
        key: str = "",
        state: str = "",
        duration: float = 0,
        rows: int = 0,
        record: dict | None = None,
    ) -> None:
        nonlocal seq
        seq += 1
        e = {
            "v": 1,
            "seq": seq,
            "run": run,
            "at": engine.utc_now(),
            "elapsed": round(time.monotonic() - started, 3),
            "kind": kind,
            "key": key,
            "state": state,
            "duration": duration,
            "rows": rows,
            "record": record,
        }
        try:
            print(json.dumps(e, separators=(",", ":")), flush=True)
        except OSError:
            stop.set()

    def listen() -> None:
        try:
            if os.read(sys.stdin.fileno(), 1) == b"C":
                stop.set()
        except OSError:
            pass

    send("start", state=op)
    result = "error"
    try:
        root = engine.load_settings().project_root
        try:
            for row in history(root):
                send("history", record=row)
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            RecursionError,
            AttributeError,
            OverflowError,
        ):
            send("check", "History", "warning")
        if op == "run":
            threading.Thread(target=listen, daemon=True).start()
            report = engine.run(
                args.input,
                run_id=run,
                cancelled=stop.is_set,
                notify=lambda *values: send("stage", *values),
            )
            result = report["status"]
            send("history", record=summary(report))
        else:
            with engine.pipeline_lock(root):
                send("check", "Execution lock", "passed")
                if op == "doctor":
                    checks = engine.doctor()
                    plan = []
                else:
                    with inspection():
                        checks = engine.doctor()
                        plan = engine.status()["stages"] if op == "status" else engine.plan(args.input)
                for item in checks:
                    send("check", item["name"], item["status"])
                for row in plan:
                    send("plan", row["stage"], row["action"])
                blocked = any(x["action"] == "blocked" for x in plan) or any(
                    x["status"] == "blocked" for x in checks
                )
                result = "attention" if blocked else "completed"
    except engine.PipelineLockError:
        result = "locked"
    except Exception:  # noqa: BLE001 - no external error text
        result = "error"
    send("end", state=result)
    return {"completed": 0, "cancelled": 130}.get(result, 1)
