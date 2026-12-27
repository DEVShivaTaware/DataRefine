"""Desktop settings, read-only probes and native keyboard regression checks."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
from datarefine.config import PROJECT_ROOT
from datarefine.gui import health, inventory
from datarefine.gui import preferences as prefs


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("theme", "remote"),
        ("scale", 200),
        ("confirm", 1),
        ("poll", True),
        ("rows", 0),
        ("delay", 20),
        ("motion", "unknown"),
        ("folder", "../data"),
        ("startup", 13),
        ("geometry", (1, False, 2, 3)),
        ("dataset", "../data"),
        ("sample", 0),
    ],
)
def test_strict(key: str, bad: object) -> None:
    """Do not coerce untrusted preferences."""
    with pytest.raises(ValueError):
        prefs.Preferences(**{key: bad})


def test_versions(tmp_path: Path) -> None:
    """Only documented states migrate."""
    assert prefs.read_preferences(tmp_path) == prefs.Preferences()
    path = tmp_path / "desktop.json"
    path.write_text('{"version":1,"reduced":true}')
    p = prefs.read_preferences(tmp_path)
    assert p.motion == "Reduced" and not p.resume
    prefs.save_preferences(tmp_path, p)
    assert (
        json.loads(path.read_bytes())["version"] == 2
        and prefs.read_preferences(tmp_path) == p
    )
    for value in (
        "{",
        "[]",
        '{"version":1,"password":"x"}',
        " " * 8193,
        '{"version":3}',
    ):
        path.write_text(value)
        with pytest.raises(ValueError):
            prefs.read_preferences(tmp_path)


def test_atomic(tmp_path: Path, monkeypatch) -> None:
    """Failure before replacement preserves the previous selection."""
    prefs.save_preferences(tmp_path, prefs.Preferences())

    def fail(*args):
        raise PermissionError

    monkeypatch.setattr(prefs.os, "replace", fail)
    with pytest.raises(PermissionError):
        prefs.save_preferences(tmp_path, prefs.Preferences(theme="Light"))
    assert prefs.read_preferences(tmp_path).theme == "Dark"
    assert len(list(tmp_path.iterdir())) == 1


def test_binary(tmp_path: Path) -> None:
    """A same-size workbook mismatch blocks detailed readiness."""
    raw = tmp_path / "data/raw"
    raw.mkdir(parents=True)
    report = tmp_path / "reports/quality"
    report.mkdir(parents=True)
    for name in (health.cli.WORKBOOK_NAME, health.cli.CSV_NAME):
        (raw / name).write_bytes(b"abc")
    digest = health.cli.sha256_file(raw / health.cli.CSV_NAME)
    (report / "dataset_metadata.json").write_text(
        json.dumps(
            {
                "original_sha256": digest,
                "generated_csv_sha256": digest,
                "original_file_size_bytes": 3,
                "generated_csv_file_size_bytes": 3,
            }
        )
    )
    assert "verified" in health.sources(tmp_path, True)
    (raw / health.cli.WORKBOOK_NAME).write_bytes(b"xyz")
    assert "expected" in health.sources(tmp_path, False)
    with pytest.raises(ValueError):
        health.sources(tmp_path, True)
    assert (raw / health.cli.WORKBOOK_NAME).read_bytes() == b"xyz"


@pytest.mark.parametrize(
    "change",
    [
        {"pending": "d" * 32},
        {"retired": "a" * 32},
        {"retired": "b" * 32},
        {"archived": True},
        {"previous": ""},
        {},
    ],
)
def test_cleanup_refuses(tmp_path: Path, change: dict) -> None:
    """No active, pending, unowned, malformed or unconfirmed cleanup."""
    home = tmp_path / ("f" * 32)
    home.mkdir()
    s = {
        "id": home.name,
        "path": "source.csv",
        "format": "csv",
        "name": "trial",
        "active": "a" * 32,
        "previous": "b" * 32,
        "retired": "c" * 32,
        "pending": "",
        "archived": False,
    }
    s.update(change)
    (home / "state.json").write_text(json.dumps(s))
    for approved in (False, True):
        with pytest.raises((OSError, ValueError)):
            inventory.cleanup(home, {"approved": approved, "generation": s["retired"]})
    assert json.loads((home / "state.json").read_bytes()) == s


def test_sanitized(tmp_path: Path, monkeypatch) -> None:
    """An offline diagnostic must not return driver text."""

    def offline(*args):
        raise RuntimeError("private-secret")

    monkeypatch.setattr(health, "database", offline)
    monkeypatch.setattr(health.cli, "_checks", lambda *a, **kw: [])
    result = health.inspect(PROJECT_ROOT, tmp_path, "", "", False)
    assert not result["ready"] and "private-secret" not in str(result)
    assert any(
        row["title"] == "Active database" and not row["ok"] for row in result["checks"]
    )


def test_native_preferences(tmp_path: Path) -> None:
    """Exercise native keyboard events, persistence, export and shutdown."""
    code = r"""
import sys,json
from pathlib import Path
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
from PySide6.QtCore import QObject,Qt,QUrl,QEventLoop,QTimer
from datarefine.gui import application as gui,health
from datarefine.gui.preferences import Preferences,save_preferences,read_preferences
gui.QtWebEngineQuick.initialize()
app=gui.QGuiApplication([])
folder=Path(sys.argv[1])
save_preferences(folder,Preferences(geometry=(50000,50000,900,600)))
e=gui.create_window(gui.PROJECT_ROOT,preferences_dir=folder)
w=e.rootObjects()[0]
assert w.screen().availableGeometry().contains(w.geometry().center())
p=e.desktop
h=e.health
def obj(key):return w.findChild(QObject,key)
def key(k,m=Qt.NoModifier):QTest.keyClick(w,k,m);QTest.qWait(80)
def pause(ms):
 loop=QEventLoop()
 QTimer.singleShot(ms,loop.quit)
 loop.exec()
for _ in range(200):
 if w.property("rendered"):break
 pause(100)
assert w.property("rendered"),w.property("phase")
w.requestActivate()
assert QTest.qWaitForWindowActive(w), "Native shortcut test requires a foreground window"
key(Qt.Key_Comma,Qt.ControlModifier)
assert obj("settings") and w.property("page")==12
key(Qt.Key_F,Qt.ControlModifier)
assert obj("settingsSearch").property("activeFocus")
key(Qt.Key_Tab)
key(Qt.Key_Backtab,Qt.ShiftModifier)
assert obj("settingsSearch").property("activeFocus")
key(Qt.Key_F1)
assert w.property("section")==12
for name,value in [("theme","Light"),("motion","Reduced"),("scale",120),("poll",10),("delay",1500)]:
 p.setValue(name,value)
assert read_preferences(folder)==p.current and w.property("reduced")
assert e.tables.timer.interval()==e.live.poll.interval()==10000
assert not e.live.enabled and not e.tables.model["watch"]
assert '"light":true' in obj("salesPlot").property("chartStyle")
p.restore(False)
assert p.current.theme=="Light"
p.restore(True)
assert read_preferences(folder)==Preferences()
def test_probe(*args):
 return {"checks":[{"title":"Python","detail":"private-path","ok":True}],"ready":True,"profile":"Retail","stamp":"now","deep":False,"elapsed":1}
health.inspect=test_probe
for i in range(3):
 w.setProperty("page",11)
 pause(450)
 assert h.timer.isActive()
 h.preview()
 assert h.state["preview"] and "private-path" not in h.state["preview"]
 for j in range(25):h.sample()
 w.setProperty("page",12)
 QTest.qWait(120)
 assert not h.timer.isActive()
assert len(h.history)==60
dest=folder/"local.json"
h.export(QUrl.fromLocalFile(str(dest)))
assert dest.read_text()==h.state["preview"]
dest.write_text("keep")
h.export(QUrl.fromLocalFile(str(dest)))
assert dest.read_text()=="keep"
h.refresh(True)
h.shutdown()
assert not h.pool.activeThreadCount()
w.close()
"""
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], check=True, timeout=85)
