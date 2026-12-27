"""Read-only query construction, privacy, pagination and local file guarantees."""

import csv
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from threading import Event
from unittest.mock import MagicMock

import pytest

from datarefine.config import PROJECT_ROOT
from datarefine.gui import explore
from datarefine.gui.explore import (
    FLAGS,
    Invalid,
    Mismatch,
    Page,
    Request,
    conditions,
    display,
    fetch,
    statement,
)
from datarefine.gui.page_export import destination, safe_text, save_page


@pytest.mark.parametrize(
    "kwargs",
    [
        {"sort": "1; DROP TABLE x"},
        {"sort": 10},
        {"descending": "ASC"},
        {"size": 101},
        {"size": 0},
        {"filters": {"flags": ["missing_customer"]}},
        {"filters": {"country": "a" * 97}},
        {"filters": {"kind": "unknown"}},
        {"filters": {"start": "2020-02-30"}},
        {"filters": {"start": "2011-01-01", "end": "2010-12-01"}},
        {"filters": {"customer_key": "test"}},
        {"filters": {"search": "x\x00y"}},
    ],
)
def test_invalid(kwargs: dict) -> None:
    """Reject invalid controls before connecting."""
    with pytest.raises(Invalid):
        Request(**{"filters": {}, **kwargs})


def test_sql_contract() -> None:
    """Only known field expressions are interpolated, literal searches stay bound."""
    value = "' OR true -- %_"
    spec = Request(
        {
            "search": value,
            "flags": ["has_zero_price"],
            "country": "France",
            "start": "2010-12-31",
            "end": "2010-12-31",
        },
        2,
        True,
        25,
    )
    sql, args = statement(spec, "run", [None] * 9 + [30])
    assert value not in sql and args.count(value) == 4 and args[-3:] == ["", 30, 25]
    assert "customer" not in sql and "OFFSET" not in sql and "SELECT *" not in sql
    assert "t.has_zero_price" in sql and "France" in args
    assert "COALESCE(t.description,'') DESC, t.source_row_number DESC LIMIT %s" in sql
    assert " < " in sql
    reverse, _ = statement(spec, "run", [None] * 9 + [30], True)
    assert "t.source_row_number ASC" in reverse and " > " in reverse
    assert str(conditions({"end": "2010-12-31"})[1][0]) == "2011-01-01"


def sample() -> Page:
    """Build a single synthetic page."""
    row = (
        "=A1",
        "@s",
        "+blank",
        -2,
        Decimal("1.020"),
        Decimal("-2.040"),
        "2010-01-01",
        "-name",
        "sale_candidate",
        1,
        *([False] * len(FLAGS)),
    )
    return Page(Request({}), "run", 1, 1, 1, [row])


def test_boundaries(tmp_path: Path) -> None:
    """No page before the first or after the last, no private token in display."""
    p = sample()
    for step in (-1, 1, 2):
        with pytest.raises(Invalid):
            fetch(tmp_path, p.request, p, step)
    with pytest.raises(Mismatch):
        display(("a" * 64, *p.rows[0][1:]))
    with pytest.raises(Mismatch):
        fetch(tmp_path, p.request)


def test_csv(tmp_path: Path) -> None:
    """Preserve exact numbers, protect spreadsheet text, refuse unsafe files."""
    path = tmp_path / "page.csv"
    updates = []
    page = sample()
    save_page(page, path, None, Event(), updates.append)
    with path.open(encoding="utf-8-sig") as stream:
        headers, cells = csv.reader(stream)
    assert updates == [1] and not any("customer" in s for s in headers)
    assert cells[:6] == ["'=A1", "'@s", "'+blank", "-2", "1.020", "-2.040"]
    assert cells[7] == "'-name"
    for prefix in ("\t", "\r", "   =", " +", "@", "-"):
        assert safe_text(prefix + "x").startswith("'")
    with pytest.raises(ValueError):
        save_page(page, path, None, Event(), updates.append)
    for bad in (
        PROJECT_ROOT / "data/raw/a.csv",
        tmp_path / "a.txt",
        Path("relative.csv"),
    ):
        with pytest.raises(ValueError):
            destination(bad)
    old = path.read_bytes()
    stop = Event()
    with pytest.raises(InterruptedError):
        save_page(page, path, destination(path), stop, lambda _: stop.set())
    assert path.read_bytes() == old and list(tmp_path.iterdir()) == [path]
    page.rows *= 101
    with pytest.raises(ValueError):
        save_page(page, path, destination(path), Event(), updates.append)


def test_read_only_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify the analyst role, load checks, exact count and empty fast path."""
    db = explore.identity(PROJECT_ROOT)
    transaction = MagicMock()
    conn = transaction.return_value.__enter__.return_value
    cur = conn.cursor.return_value.__enter__.return_value
    cur.fetchone.side_effect = [
        (db["processed_sha256"], db["audit_run_id"], db["database_rows"]),
        (0,),
        None,
    ]
    monkeypatch.setattr(explore, "transaction", transaction)
    monkeypatch.setattr(explore, "load_database_settings", lambda: "config")
    page = fetch(PROJECT_ROOT, Request({"invoice": "none"}))
    assert not page.rows and page.matches == 0
    transaction.assert_called_once_with("config", "analyst")
    conn.set_session.assert_called_once_with(
        readonly=True, isolation_level="REPEATABLE READ"
    )
    assert cur.execute.call_count == 3
    assert "count(*)" in cur.execute.call_args.args[0]
    cur.fetchall.assert_not_called()
    with pytest.raises(Mismatch):
        fetch(PROJECT_ROOT, Request({}))


def test_gui_race(tmp_path: Path) -> None:
    """Exercise real Qt event delivery, delayed reads and shutdown without PostgreSQL."""
    pytest.importorskip("PySide6")
    code = """
import sys,threading
from pathlib import Path
from PySide6.QtCore import QObject,QTimer
from PySide6.QtQuick import QQuickWindow
from datarefine.gui import application as gui, explorer
from datarefine.gui.explore import Page
gate=threading.Event()
started=threading.Event()
closing=threading.Event()
def fake(root,req,prior,step):
    if not req.filters:
        started.set()
        gate.wait(5)
        raise OSError('secret')
    if 'stock' in req.filters:
        closing.set()
        gate.wait(0.3)
        raise OSError('secret')
    if 'invoice' in req.filters:
        raise OSError('secret')
    return Page(req,'run',1,0,1,[])
explorer.fetch=fake
gui.QtWebEngineQuick.initialize()
app=gui.QGuiApplication([])
engine=gui.create_window(Path(sys.argv[1]))
w=engine.rootObjects()[0]
assert isinstance(w,QQuickWindow)
w.setProperty('reduced',True)
w.setProperty('page',1)
v=w.findChild(QObject,'dataset')
assert started.wait(3)
events=[]
def result(data):
    events.append(data)
    if len(events)==1:
        gate.set()
        QTimer.singleShot(200,lambda:engine.explorer.query({'filters':{'invoice':'a'}},0))
    else:
        gate.clear()
        engine.explorer.query({'filters':{'stock':'x'}},0)
        closing.wait(2)
        w.close()
engine.explorer.result.connect(result)
engine.explorer.query({'filters':{'search':'missing'}},0)
QTimer.singleShot(10000,app.quit)
app.exec()
assert len(events)==2 and events[0]['matches']==0 and events[0]['rows']==[]
assert events[1]['error'].startswith('Database unavailable') and 'secret' not in str(events)
assert closing.is_set() and not engine.explorer.pool.activeThreadCount()
assert w.property('reduced') and not w.isVisible()
del v,w,engine
"""
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], check=True, timeout=40)
