"""Versioned retail publication with a single authoritative local commit record."""

import hashlib
import json
import os
import re
import secrets
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from dotenv import dotenv_values

from datarefine.acquisition import CSV_NAME, sha256_file
from datarefine.config import PROJECT_ROOT, load_settings
from datarefine.database.docker import _run, find_docker
from datarefine.pipeline import pipeline_lock, utc_now
from datarefine.pipeline_events import KEYS
from datarefine.pipeline_publication import checked
from datarefine.pipeline_state import CODE_PATHS
from datarefine.sync_engine import Control, provision, require, resource
from datarefine.sync_source import Unstable, Unsupported, capture, compare, plan


def fingerprint() -> str:
    """Bind logical policy and all pipeline code, including SQL, to the plan."""
    h = hashlib.sha256(b"retail-v1|flag|1.5|100|GBP|source-sha256+row")
    for rel in sorted(
        {p for paths in CODE_PATHS.values() for p in paths}
        | {
            "src/datarefine/profiling_bins.py",
            "src/datarefine/currency.py",
            "sql/migrations",
            "src/datarefine/sync_source.py",
        }
    ):
        path = PROJECT_ROOT / rel
        for f in (
            sorted(path.glob("*.sql" if rel.startswith("sql") else "*.py"))
            if path.is_dir()
            else [path]
        ):
            h.update(f.name.encode())
            h.update(bytes.fromhex(sha256_file(f)))
    return h.hexdigest()


def write_state(home: Path, data: dict) -> None:
    """Commit metadata, active pointer and history in one same-directory replacement."""
    target = checked(home, "state.json")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=home, delete=False) as handle:
            temp = Path(handle.name)
            handle.write(json.dumps(data, allow_nan=False).encode())
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def read_state(home: Path) -> dict:
    """Reject malformed pointers before resolving any generation directory."""
    path = checked(home, "state.json")
    if not path.exists():
        return {
            "version": 1,
            "logical": "retail-inbox",
            "history": [],
            "active": {},
            "previous": {},
            "pending": "",
            "retired": "",
        }
    with path.open("rb") as f:
        raw = f.read(131073)
    require(len(raw) <= 131072)
    state = json.loads(raw)
    require(
        state["version"] == 1
        and state["logical"] == "retail-inbox"
        and len(state["history"]) <= 20
    )
    ids = []
    for name in ("active", "previous"):
        item = state[name]
        if item:
            ids.append(item["id"])
            for key in ("source", "manifest", "config"):
                require(re.fullmatch("[a-f0-9]{64}", item[key]))
    ids.extend(x for x in (state["pending"], state["retired"]) if x)
    require(len(set(ids)) == len(ids))
    require(isinstance(state["history"], list))
    for row in state["history"]:
        require(isinstance(row, dict) and type(row.get("seconds")) in (int, float))
        require(re.fullmatch(r"[0-9T:.+-]{19,40}", row["end"]))
        require(
            row["change"]
            in {
                "Unchecked",
                "Initial snapshot",
                "Unchanged",
                "Append only",
                "Encoding or configuration",
                "Deleted records",
                "Reordered",
                "Complete replacement",
                "Modified or substituted records",
                "Mixed changes",
            }
        )
        require(
            row["strategy"] in {"Deferred", "Rejected", "Full refresh", "No operation"}
        )
        require(
            row["outcome"]
            in {
                "Updated",
                "Cancelled",
                "Unchanged",
                "Unsupported schema",
                "Insufficient disk space",
                "Missing source",
                "Missing evidence",
                "Access denied",
                "Invalid source",
                "Unstable or incomplete source",
                "Failed • Provisioning",
                "Failed • Processing",
                "Failed • Verification",
            }
            or row["outcome"] in {"Failed • " + k for k in KEYS}
        )
    if state["active"]:
        require(state["active"].get("outcome") == "Updated")
        require(re.fullmatch(r"[0-9T:.+-]{19,40}", state["active"]["end"]))
    for key in ids:
        resource(key)
    return state


def dispose(home: Path, key: str) -> None:
    """Only retire this journal's unreachable generation with exact resource ownership."""
    state = read_state(home)
    require(key and key in (state["pending"], state["retired"]))
    project = resource(key)
    folder = checked(home, key)
    require(
        folder.parent == home
        and folder.resolve() == folder
        and home.parent == PROJECT_ROOT / "logs"
    )
    require(re.fullmatch("retail-sync|retail-demo-[a-f0-9]{8}", home.name))
    if not folder.exists():
        return
    require(folder.is_dir())
    if not (folder / "owned").exists():
        require(checked(folder, "candidate").read_bytes() == key.encode())
    if (folder / "owned").exists():
        require(checked(folder, "owned").read_bytes() == project.encode())
        docker = find_docker()
        with pipeline_lock(folder):

            def run(*args: str) -> str:
                return _run(docker, list(args), PROJECT_ROOT)

            for kind, ident in [
                ("container", project + "-postgres"),
                ("volume", project + "_postgres_data"),
                ("network", project + "_private"),
            ]:
                options = ["-a"] if kind == "container" else []
                label = "Config.Labels" if kind == "container" else "Labels"
                names = run(
                    kind,
                    "ls",
                    *options,
                    "--filter",
                    "label=com.docker.compose.project=" + project,
                    "--format",
                    "{{.Names}}" if kind == "container" else "{{.Name}}",
                ).splitlines()
                if not names:
                    continue
                require(
                    names == [ident]
                    and run(
                        kind,
                        "inspect",
                        "--format",
                        "{{index ." + label + ' "com.docker.compose.project"}}',
                        ident,
                    )
                    == project
                )
                if kind == "container":
                    run("container", "stop", ident)
                run(kind, "rm", ident)
    shutil.rmtree(folder)


def record(home: Path, state: dict, entry: dict) -> None:
    """Retain a bounded aggregate history. Never store a row or a driver message."""
    state["history"] = [entry, *state["history"]][:20]
    write_state(home, state)


def publish(home: Path, state: dict, entry: dict) -> None:
    """Rotate only after candidate readers have all verified the same generation."""
    require(entry["id"] == state["pending"] and not state["retired"])
    replacement = {
        **state,
        "active": entry,
        "previous": state["active"],
        "pending": "",
        "retired": state["previous"].get("id", ""),
    }
    record(home, replacement, entry)


def synchronize(
    home: Path, control: Control, notice: Callable, verify: Callable
) -> tuple:
    """Called by the workspace lease holder under the authoritative pipeline lock."""
    state = read_state(home)
    start = time.monotonic()
    old = state["active"]
    source = checked(home, "inbox/retail.csv")
    for slot in ("pending", "retired"):
        if state[slot]:
            notice("Reconciling staging")
            dispose(home, state[slot])
            state[slot] = ""
            write_state(home, state)
    control.check()
    key = secrets.token_hex(16)
    entry = {
        "id": key,
        "prior": old.get("source", ""),
        "started": utc_now(),
        "strategy": "Deferred",
        "change": "Unchecked",
    }
    folder = checked(home, key)
    state["pending"] = key
    write_state(home, state)
    folder.mkdir()
    (folder / "candidate").write_bytes(key.encode())
    phase = "Capture"
    bundle = None
    try:
        if shutil.disk_usage(home).free < 4 * 1024**3:
            raise BufferError
        target = folder / "capture.csv"
        for attempt in range(3):
            control.check()
            try:
                entry.update(
                    capture(
                        source,
                        target,
                        load_settings().max_input_file_size_bytes,
                        control.check,
                        notice,
                    )
                )
                break
            except (Unstable, FileNotFoundError, PermissionError):
                target.unlink(missing_ok=True)
                if attempt == 2:
                    raise
                time.sleep(0.6)
        notice("Validating and planning")
        phase = "Validation"
        previous = checked(home, old["id"] + "/data/raw/" + CSV_NAME) if old else None
        if previous:
            keyfile = checked(home, "workspace.key")
            require(
                keyfile.stat().st_size == 64
                and keyfile.read_text(encoding="ascii")
                == dotenv_values(
                    checked(previous.parents[2], ".env"), interpolate=False
                )["CUSTOMER_HMAC_KEY"]
            )
        if previous:
            require(sha256_file(previous) == old["source"])
        t = time.monotonic()
        entry["config"] = fingerprint()
        same = entry["source"] == entry["prior"]
        entry["strategy"], entry["reason"] = plan(
            same, entry["config"] == old.get("config")
        )
        entry["planning_seconds"] = time.monotonic() - t
        if entry["strategy"] == "No operation":
            entry.update(change="Unchanged", rows=old["rows"])
            notice("Checking previous publication")
            bundle = verify(previous.parents[2], old)
            entry["outcome"] = "Unchanged"
        else:
            t = time.monotonic()
            entry.update(compare(previous, target, control.check))
            entry["classification_seconds"] = time.monotonic() - t
            notice(entry["change"] + " • Full refresh")
            control.check()
            phase = "Provisioning"
            secret = checked(home, "workspace.key")
            if not secret.exists():
                require(not old)
                with secret.open("x", encoding="ascii") as f:
                    f.write(secrets.token_hex(32))
            require(secret.stat().st_size == 64)
            provision(
                folder,
                entry["source"],
                entry["rows"],
                secret.read_text(encoding="ascii"),
            )
            phase = "Processing"

            def stage(name: str, status: str) -> None:
                nonlocal phase
                if status == "running":
                    phase = name
                    notice("Processing • " + name)

            control.execute(folder, entry["source"], stage)
            control.check()
            phase = "Verification"
            notice("Verifying generation")
            require(fingerprint() == entry["config"])
            entry["manifest"] = sha256_file(
                checked(folder, "reports/pipeline/pipeline_run_summary.json")
            )
            bundle = verify(folder, entry)
            report = bundle["run"]
            entry.update(
                processing=report["pipeline_run_id"],
                load=report["database_loading_run_id"],
                signed=bundle["signed"],
                reconciliation=report["financial_reconciliation_status"],
                outcome="Updated",
            )
        control.check()
    except InterruptedError:
        entry["outcome"] = "Cancelled"
    except Unsupported:
        entry.update(outcome="Unsupported schema", strategy="Rejected")
    except FileNotFoundError:
        entry["outcome"] = (
            "Missing source" if phase == "Capture" else "Missing evidence"
        )
    except PermissionError:
        entry["outcome"] = "Access denied"
    except BufferError:
        entry["outcome"] = "Insufficient disk space"
    except Unstable:
        entry["outcome"] = "Unstable or incomplete source"
    except Exception:  # noqa: BLE001 - only fixed categories leave the worker
        entry["outcome"] = (
            "Invalid source"
            if phase in ("Capture", "Validation")
            else "Failed • " + phase
        )
        if phase in ("Capture", "Validation"):
            entry["strategy"] = "Rejected"
    entry.update(seconds=round(time.monotonic() - start, 3), end=utc_now())
    if entry["outcome"] == "Updated":
        notice("Publishing")
        if not control.stop.is_set():
            publish(home, state, entry)
            return entry, bundle
        entry["outcome"] = "Cancelled"
    dispose(home, key)
    state["pending"] = ""
    record(home, state, entry)
    return entry, bundle if entry["outcome"] == "Unchanged" else None
