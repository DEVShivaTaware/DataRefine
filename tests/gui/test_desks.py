"""Read-only SQL, publication boundaries and native lifecycle regressions."""

import json
import shutil
import subprocess
import sys
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from threading import Event
from unittest.mock import MagicMock

import pytest

from datarefine.config import PROJECT_ROOT
from datarefine.gui import catalog as db

pytest.importorskip("PySide6")
from datarefine.gui import library as lib


@pytest.mark.parametrize(
    "bad",
    [
        "customers",
        "pipeline_runs",
        "schema_migrations",
        "products; DROP TABLE x",
        "invoices --",
    ],
)
def test_private_table(bad: str) -> None:
    """No generic relation or column names reach the driver."""
    cur = MagicMock()
    with pytest.raises(KeyError):
        db.preview(cur, bad, "", False, 0, "test")
    cur.execute.assert_not_called()
    assert all("customer_key" not in cols for cols in db.PUBLIC.values())


def test_preview_bounds_and_parameters() -> None:
    """Keep malicious text as data and enforce projection and result limits."""
    cur = MagicMock()
    cur.description = [(c,) for c in db.PUBLIC["products"]]
    cur.fetchmany.return_value = [("S", False)] * 26
    value = "'; DELETE FROM products; --"
    page = db.preview(cur, "products", value, True, 1, "run")
    statement, args = cur.execute.call_args.args
    assert value not in statement and args == [value, 25]
    assert "ORDER BY stock_code DESC LIMIT 26" in statement
    assert page["more"] and len(page["rows"]) == 25
    for n in [-1, 40, True]:
        with pytest.raises(ValueError):
            db.preview(cur, "products", "", False, n, "run")
    cur.description = [("customer_key",)]
    with pytest.raises(ValueError):
        db.preview(cur, "products", "", False, 0, "run")
    with pytest.raises(ValueError):
        db.safe("a" * 64)
    cur.fetchmany.return_value = [("row",)] * 28
    with pytest.raises(ValueError):
        db.columns(cur, ("customer_key",), 26)


def test_catalog_pins(tmp_path: Path) -> None:
    """A replaced file, including a read-only privacy violation, is not trusted."""
    for key in db.QUERIES:
        assert db.template(PROJECT_ROOT, key).startswith("--")
        assert "customer_key" not in db.SCHEMAS[key]
    folder = tmp_path / "sql/analysis"
    folder.mkdir(parents=True)
    name = db.QUERIES[0]
    (folder / (name + ".sql")).write_text(
        "-- altered\nSELECT customer_key FROM datarefine.customers;"
    )
    for key in [name, "../other", "UPDATE", "COPY", "CREATE", "DROP", "TRUNCATE"]:
        with pytest.raises(ValueError):
            db.template(tmp_path, key)


def test_schema_edges_and_grants() -> None:
    """Exercise FK interpretation without accessing a live database."""
    cur = MagicMock()
    cur.fetchone.side_effect = [("fixture", "17", 123, "on")] + [
        (1, 10, 5, 15, True, False)
    ] * 5

    def execute(sql: str, *_args) -> None:
        if "FROM pg_attribute" in sql:
            cur.description = [("field",), ("kind",), ("required",)]
            cur.fetchmany.return_value = [("ref", "text", False)]
        elif "FROM pg_indexes" in sql:
            cur.description = [("indexdef",)]
            cur.fetchmany.return_value = []
        elif "FROM pg_constraint" in sql:
            cur.description = [
                (s,)
                for s in ["label", "category", "definition", "local", "target", "remote", "valid"]
            ]
            cur.fetchmany.return_value = (
                [("fk", "f", "FOREIGN KEY", "ref", "customers", "key", True)]
                if _args[0][0] == "datarefine.invoices"
                else []
            )

    cur.execute.side_effect = execute
    result = db.metadata(cur)
    assert len(result["tables"]) == 5 and len(result["edges"]) == 1
    assert result["edges"][0]["ratio"] == "0..1"
    cur.fetchone.side_effect = [
        ("fixture", "17", 123, "on"),
        (1, 10, 5, 15, True, True),
    ]
    with pytest.raises(ValueError):
        db.metadata(cur)


def test_database_generation_and_timeout(tmp_path: Path, monkeypatch) -> None:
    """Rotate isolated run identity, exercise stale rejection and cursor release."""
    for name in (lib.RUN, "quality/database_reconciliation.json"):
        path = tmp_path / "reports" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PROJECT_ROOT / "reports" / name, path)
    runfile = tmp_path / "reports" / lib.RUN
    run = json.loads(runfile.read_bytes())
    reconciliation = tmp_path / "reports/quality/database_reconciliation.json"
    audit = json.loads(reconciliation.read_bytes())
    connection = MagicMock()
    cur = connection.cursor.return_value.__enter__.return_value

    @contextmanager
    def session(settings, role):
        assert role == "analyst"
        try:
            yield connection
        finally:
            connection.close()

    monkeypatch.setattr(db, "transaction", session)
    monkeypatch.setattr(db, "load_database_settings", lambda: None)
    monkeypatch.setattr(db, "metadata", lambda _: {"tables": []})
    monkeypatch.setattr(db, "template", lambda *_: "-- fixture")

    def read() -> dict:
        return db.inspect_db(tmp_path, "db", {}, lambda _: None)

    def live() -> tuple:
        return (
            audit["run_id"],
            audit["processed_sha256"],
            audit["source_sha256"],
            audit["audit_run_id"],
            audit["database_rows"],
            Decimal(audit["database_financial"]["signed"]),
        )

    cur.fetchone.return_value = live()
    first = read()
    connection.set_session.assert_called_once_with(
        readonly=True, isolation_level="REPEATABLE READ"
    )
    assert "statement_timeout" in cur.execute.call_args_list[0].args[0]
    audit["run_id"] = "e" * 32
    cur.fetchone.return_value = live()
    assert read()["stale"]
    reconciliation.write_text(json.dumps(audit))
    run["component_run_ids"]["database_load"] = run["database_loading_run_id"] = audit[
        "run_id"
    ]
    for stage in run["stages"]:
        key = "reports/quality/database_reconciliation.json"
        if key in stage["output_artifacts"]:
            stage["output_artifacts"][key] = lib.sha(reconciliation.read_bytes())
    runfile.write_text(json.dumps(run))
    assert read()["load"] != first["load"]
    with pytest.raises(ValueError):
        db.inspect_db(tmp_path, "sql", first, lambda _: None)
    assert connection.close.call_count == 4


@pytest.fixture
def reports(tmp_path: Path) -> Path:
    """Copy only aggregate fixtures."""
    shutil.copytree(PROJECT_ROOT / "reports", tmp_path / "reports")
    return tmp_path


def test_revision_and_export(reports: Path) -> None:
    """Bind verified bytes to one generation, including during export."""
    state = lib.inventory(reports)
    assert not state["stale"]
    items = {item["key"]: item for item in state["items"]}
    name = "analysis/executive_findings.md"
    assert items[name]["status"] == "Verified"
    assert items[lib.RUN]["status"] == "Unverified"
    with pytest.raises(ValueError):
        lib.open_report(reports, items[lib.RUN], state["version"], True)
    path = reports / "reports" / name
    assert (
        lib.open_report(reports, items[name], state["version"], True)
        == path.read_bytes()
    )
    run = reports / "reports" / lib.RUN
    manifest = json.loads(run.read_bytes())
    manifest["pipeline_run_id"] = "f" * 32
    run.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        lib.open_report(reports, items[name], state["version"])
    path.write_text("<script>bad</script>")
    (reports / "reports/analysis/executive_findings.pdf").unlink()
    changed = lib.inventory(reports)
    assert changed["version"] != state["version"]
    statuses = {x["key"]: x["status"] for x in changed["items"]}
    assert (
        statuses[name] == "Corrupted"
        and statuses["analysis/executive_findings.pdf"] == "Missing"
    )


@pytest.mark.parametrize(
    "name",
    [
        "../.env",
        "charts/unknown.svg",
        "C:/private.txt",
        "pipeline/stage_cache.json",
        "quality/cleaning_log.csv",
    ],
)
def test_inventory_allowlist(tmp_path: Path, name: str) -> None:
    """Refuse paths outside the approved inventory before file access."""
    with pytest.raises(ValueError):
        lib.content(tmp_path, name, {}, {})


@pytest.mark.parametrize(
    "payload",
    [
        b"<script>alert(1)</script>",
        b"![image](https://remote)",
        b"a" * 64,
        b"password=secret",
        b"x" * 512001,
    ],
)
def test_unsafe_report(tmp_path: Path, payload: bytes) -> None:
    """Even a matching replacement digest does not authorize active text."""
    name = "analysis/sql_findings.md"
    file = tmp_path / "reports" / name
    file.parent.mkdir(parents=True)
    file.write_bytes(payload)
    with pytest.raises(ValueError):
        lib.content(
            tmp_path,
            name,
            {"source_sha256": "x", "processed_sha256": "y"},
            {name: lib.sha(payload)},
        )


def test_publication(tmp_path: Path) -> None:
    """Formula-safe text, exact monetary strings and cancelled overwrite."""
    raw = lib.csv_data(["country", "amount"], [["=A1", "-12.340"], ["@SUM", "0.000"]])
    assert b"'=A1,-12.340" in raw and b"'@SUM" in raw
    with pytest.raises(ValueError):
        lib.guard_media(b"%PDF-1.4 /J#53 %%EOF", True)
    with pytest.raises(ValueError):
        lib.guard_media(b"<svg/>", False)
    dest = tmp_path / "out.csv"
    stop = Event()
    lib.write_file(dest, None, raw, stop, ".csv")
    old = dest.stat()
    stop.set()
    with pytest.raises(InterruptedError):
        lib.write_file(dest, old, b"new", stop, ".csv")
    assert dest.read_bytes() == raw and list(tmp_path.iterdir()) == [dest]


def test_native_desk_lifecycle(tmp_path: Path) -> None:
    """Use native Qt with an isolated fake slow connection and real report reads."""
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
from PySide6.QtQuick import QQuickWindow
from PySide6.QtCore import QObject,QTimer
from datarefine.gui import application as gui,desk
from threading import Event
gui.QtWebEngineQuick.initialize()
app=gui.QGuiApplication([])
e=gui.create_window(gui.PROJECT_ROOT)
w=e.rootObjects()[0]
assert isinstance(w,QQuickWindow)
w.setProperty('reduced',True)
w.resize(740,560)
cancelled=Event()
started=Event()
class Conn:
    closed=False
    def cancel(self):cancelled.set()
def slow(root,job,args,attach):
    attach(Conn())
    started.set()
    cancelled.wait(8)
    return {'obsolete':True}
desk.inspect_db=slow
w.setProperty('page',9)
assert started.wait(4)
old=e.catalog.current
e.catalog.request('db',{})
e.catalog.publish(old,{'obsolete':True},'')
assert not e.catalog.state and cancelled.wait(4)
e.catalog.shutdown()
assert not e.catalog.pool.activeThreadCount()
for _ in range(5):
    w.setProperty('page',10)
    w.setProperty('page',9)
assert len(w.findChildren(QObject,'reportsPanel'))==1
assert w.property('reduced')
e.library.shutdown()
assert not e.library.pool.activeThreadCount()
QTimer.singleShot(50,w.close)
assert app.exec()==0
del e
""",
        ],
        check=True,
        timeout=45,
    )
