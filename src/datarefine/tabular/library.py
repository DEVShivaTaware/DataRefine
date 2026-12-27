"""Private journal, proposal review and versioned table publication."""

import hashlib
import json
import secrets
import shutil
import time
from collections.abc import Callable
from pathlib import Path

from datarefine.acquisition import sha256_file
from datarefine.pipeline import utc_now
from datarefine.pipeline_publication import checked
from datarefine.sync_store import write_state

from . import GENERIC, Issue, check
from . import storage as db
from .charts import chart
from .engine import analyze, public
from .source import capture, identity, infer, read


def encode(obj: object) -> bytes:
    return json.dumps(obj, allow_nan=False, sort_keys=True, default=str).encode()


def digest(obj: object) -> str:
    return hashlib.sha256(encode(obj)).hexdigest()


def get(folder: Path, file: str, limit: int = 4 << 20) -> dict:
    path = checked(folder, file)
    check(path.stat().st_size <= limit, "Oversized artifact")
    return json.loads(path.read_bytes())


def state(home: Path) -> dict:
    s = get(home, "state.json", 128 << 10)
    check(s["id"] == db.token(home.name))
    check(
        s["format"] in GENERIC.formats
        and Path(s["path"]).suffix.lower() == "." + s["format"]
    )
    name_ok(s["name"])
    for k in ("active", "previous", "pending", "retired"):
        if s[k]:
            db.token(s[k])
    ids = [s[k] for k in ("active", "previous", "pending", "retired") if s[k]]
    check(len(ids) == len(set(ids)))
    return s


def name_ok(name: str) -> str:
    check(
        0 < len(name.strip()) <= 64 and name.isprintable(), "Enter a short dataset name"
    )
    return name.strip()


def summary(s: dict) -> dict:
    return {
        k: s[k]
        for k in (
            "name",
            "id",
            "active",
            "previous",
            "created",
            "updated",
            "format",
            "rows",
            "width",
            "archived",
            "pending",
        )
    }


def inventory(root: Path) -> list:
    result = []
    for home in root.iterdir():
        if len(home.name) != 32:
            continue
        s = state(checked(root, db.token(home.name)))
        row = summary(s)
        try:
            identity(Path(s["path"]))
            row["available"] = True
        except (OSError, ValueError):
            row["available"] = False
        result.append(row)
    return sorted(result, key=lambda x: x["updated"], reverse=True)


def check_inventory(home: Path, s: dict, *, removing: bool = False) -> None:
    """Reject unknown files and redirected or shared entries before reclamation."""
    check(home.resolve() == home and home.name == db.token(s["id"]))
    generations = {s[k] for k in ("active", "previous", "pending", "retired") if s[k]}
    files = {"state.json", "private.json", "roles.ready"}
    allowed = {
        "manifest.json",
        "schema.json",
        "database.json",
        "chart.json",
        "profile.json",
        "processed.json",
        "lineage.json",
        "audit.json",
        "source." + s["format"],
    }
    for entry in home.iterdir():
        path = checked(home, entry.name)
        if entry.name in generations:
            check(path.is_dir())
            for member in path.iterdir():
                check(member.name in allowed, "Unexpected generation file")
                regular = checked(path, member.name)
                check(regular.is_file() and regular.stat().st_nlink == 1)
        else:
            check(
                entry.name in files and path.is_file() and path.stat().st_nlink == 1,
                "Unexpected library file",
            )
    if removing:
        check(s["archived"] and not Path(s["path"]).is_relative_to(home))


def recover(home: Path, s: dict) -> None:
    """Reclaim only explicitly journalled unpublished and retired generations."""
    if s["pending"] or s["retired"]:
        check_inventory(home, s)
    for key in ("pending", "retired"):
        if g := s[key]:
            path = checked(home, db.token(g))
            if checked(home, "private.json").exists():
                db.start(home)
                db.drop(home, g)
            if path.exists():
                shutil.rmtree(path)
            s[key] = ""
            write_state(home, s)


def open_version(home: Path, s: dict, tick: Callable, verify: bool = True) -> tuple:
    """Verify all bytes before any model or chart is exposed."""
    g = s["active"]
    folder = checked(home, db.token(g))
    manifest = get(folder, "manifest.json")
    check(
        digest(manifest) == s["manifest"]
        and manifest["dataset"] == home.name
        and manifest["generation"] == g,
        "Manifest mismatch",
    )
    check(
        set(manifest["files"])
        == {
            "source." + s["format"],
            "profile.json",
            "schema.json",
            "processed.json",
            "lineage.json",
            "chart.json",
            "audit.json",
            "database.json",
        },
        "Unexpected generation inventory",
    )
    for key, h in manifest["files"].items():
        check(
            Path(key).name == key
            and "/" not in key
            and "\\" not in key
            and key not in (".", "..")
        )
        check(sha256_file(checked(folder, key)) == h, "Artifact changed")
    check(
        digest(get(folder, "schema.json")) == manifest["configuration"],
        "Schema fingerprint mismatch",
    )
    report = get(folder, "profile.json")
    table = get(folder, "processed.json", 128 << 20)
    check(
        report["processed"] == s["rows"] == len(table) and report["width"] == s["width"]
    )
    spec = s.get("chart", {})
    if verify:
        db.start(home)
        db.verify(home, g, report["columns"], table, tick)
    view = dict(
        **summary(s),
        profile=report,
        manifest=manifest,
        chart=chart(report, table, spec),
        spec=spec,
    )
    return view, table


def prepare(path: Path, dest: Path, settings: dict, tick: Callable) -> tuple:
    hashvalue = capture(path, dest, 0.15)
    start = time.perf_counter()
    if dest.suffix == ".xlsx" and "sheet" not in settings:
        from .source import stream

        book_info = {"options": {"sheet": 0}}
        list(stream(dest, {"sheet": -1}, book_info))
        check(book_info["sheets"], "No visible worksheets")
        return hashvalue, book_info
    info, sample = read(dest, settings, True, tick)
    parsed = time.perf_counter()
    columns = [
        infer(k, list(v), info["options"])
        for k, v in zip(info["labels"], zip(*sample, strict=True), strict=True)
    ]
    return hashvalue, dict(
        **info,
        columns=columns,
        count=len(sample),
        inspect=parsed - start,
        inference=time.perf_counter() - parsed,
    )


def review(
    source: Path, info: dict, columns: list, drop: bool, tick: Callable, stage: Callable
) -> tuple:
    stage("Validating records")
    actual, rows = read(source, info["options"], False, tick)
    check(
        actual["labels"] == info["labels"] and actual["worksheet"] == info["worksheet"],
        "Schema drift · review the source and import separately",
    )
    stage("Profiling and planning")
    report, table, audit = analyze(actual, rows, columns, drop, tick)
    return report, table, audit


def classify(previous: Path, source: Path, o: dict, tick: Callable) -> str:
    """Compare complete logical records including order and duplicate multiplicity."""
    from itertools import islice

    from .source import stream

    def hashes(p: Path) -> list:
        result = []
        for i, row in enumerate(islice(stream(p, o, {}), o["header"], None)):
            if not i % 1024:
                tick()
            check(i < 200000 and len(row) <= 80)
            result.append(digest(row))
        return result

    a, b = hashes(previous), hashes(source)
    if a == b:
        return "Serialization changed"
    if a == b[: len(a)]:
        return "Appended"
    if sorted(a) == sorted(b):
        return "Reordered"
    it = iter(a)
    if len(a) > len(b) and all(v in it for v in b):
        return "Deleted"
    return "Edited or replaced"


def publish(
    home: Path,
    s: dict,
    src: Path,
    config: dict,
    proposal: tuple,
    change: str,
    tick: Callable,
    stage: Callable,
) -> dict:
    """Stage the new database and files then replace one local commit record."""
    report, table, audit = proposal
    check(report["processed"] > 0, "No retained rows")
    check(
        all(
            not c.get("invalid") or c["policy"] == "Quarantine invalid"
            for c in report["columns"]
        ),
        "Correct types or quarantine invalid values first",
    )
    tick()
    g = secrets.token_hex(16)
    s["pending"] = g
    write_state(home, s)
    folder = checked(home, g)
    folder.mkdir()
    source = "source" + src.suffix.lower()
    shutil.copyfile(src, folder / source)
    check(sha256_file(src) == sha256_file(folder / source), "Source copy mismatch")
    dbtime = time.perf_counter()
    stage("Preparing isolated PostgreSQL")
    db.start(home)
    tick()
    stage("Loading and verifying PostgreSQL")
    db.load(home, g, report["columns"], table, tick)
    db.verify(home, g, report["columns"], table, tick)
    report["timing"]["database"] = time.perf_counter() - dbtime
    stage("Verifying reports")
    t = time.perf_counter()
    spec = s.get("chart", {})
    try:
        plot = chart(report, table, spec)
    except Issue:
        spec = {}
        plot = chart(report, table, spec)
    reports = {
        "profile.json": report,
        "schema.json": config,
        "processed.json": table,
        "lineage.json": audit,
        "chart.json": plot,
        "audit.json": {k: v for k, v in report.items() if k != "columns"},
        "database.json": {
            "load": g,
            "rows": len(table),
            "fields": {c["field"]: db.dtype(c) for c in report["columns"] if public(c)},
        },
    }
    for name, data in reports.items():
        (folder / name).write_bytes(encode(data))
    hashes = {p.name: sha256_file(p) for p in folder.iterdir()}
    manifest = {
        "dataset": home.name,
        "generation": g,
        "previous": s["active"],
        "verified": utc_now(),
        "files": hashes,
        "configuration": digest(config),
        "change": change,
        "reportSeconds": time.perf_counter() - t,
    }
    (folder / "manifest.json").write_bytes(encode(manifest))
    new = dict(
        s,
        active=g,
        previous=s["active"],
        retired=s["previous"],
        pending="",
        updated=manifest["verified"],
        rows=len(table),
        width=report["width"],
        manifest=digest(manifest),
        chart=spec,
    )
    result, _ = open_version(home, new, tick, False)
    tick()
    write_state(home, new)
    return result


def create(root: Path, name: str, path: Path) -> tuple:
    check(len(inventory(root)) < 12, "Library limit reached")
    name = name_ok(name)
    home = checked(root, secrets.token_hex(16))
    home.mkdir()
    s = {
        "id": home.name,
        "name": name_ok(name),
        "path": str(path),
        "format": path.suffix.lower()[1:],
        "created": utc_now(),
        "updated": "",
        "active": "",
        "previous": "",
        "retired": "",
        "pending": "",
        "archived": False,
        "rows": 0,
        "width": 0,
        "profile": GENERIC.name,
    }
    write_state(home, s)
    return home, s


def refresh(
    home: Path, s: dict, src: Path, tick: Callable, stage: Callable, force: bool
) -> dict:
    recover(home, s)
    check(s["active"] and not s["archived"])
    active = checked(home, s["active"])
    stage("Checking stable source")
    value = capture(Path(s["path"]), src)
    if not force:
        with src.open("rb") as stream:
            stream.seek(-1, 2)
            check(
                stream.read(1) == b"\n",
                "Waiting for complete CSV · final newline required",
            )
    old, prior_table = open_version(home, s, tick)
    del prior_table
    if not force and old["manifest"]["files"]["source" + src.suffix] == value:
        return old
    config = get(active, "schema.json")
    proposal = review(src, config, config["columns"], config["drop"], tick, stage)
    check(not proposal[0]["invalid"] or force, "Type drift · review the source")
    change = classify(active / ("source" + src.suffix), src, config["options"], tick)
    return publish(home, s, src, config, proposal, change, tick, stage)
