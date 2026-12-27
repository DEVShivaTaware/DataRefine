"""Aggregate trust boundaries and UI state transitions."""

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from datarefine.config import PROJECT_ROOT
from datarefine.gui.snapshot import Stale, snapshot


@pytest.fixture
def reports(tmp_path: Path) -> Path:
    """Copy only the public dashboard inputs."""
    for name in (
        "pipeline/pipeline_run_summary.json", "analysis/analysis_summary.json",
        "analysis/monthly_sales_performance.csv", "analysis/country_performance.csv",
        "quality/cleaning_summary.json", "quality/database_reconciliation.json",
        "charts/visualization_manifest.json",
    ):
        target = tmp_path / "reports" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PROJECT_ROOT / "reports" / name, target)
    return tmp_path


def test_missing_and_stale(reports: Path) -> None:
    """An altered CSV or missing audit cannot produce a verified dashboard."""
    path = reports / "reports/analysis/country_performance.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(Stale):
        snapshot(reports)
    (reports / "reports/quality/cleaning_summary.json").unlink()
    with pytest.raises(FileNotFoundError):
        snapshot(reports)


@pytest.mark.parametrize("field", ["loaded_record_count", "status"])
def test_inconsistent_run(reports: Path, field: str) -> None:
    """The last run must reconcile with loaded counts and be complete."""
    path = reports / "reports/pipeline/pipeline_run_summary.json"
    run = json.loads(path.read_bytes())
    run[field] = 0
    path.write_text(json.dumps(run))
    with pytest.raises(ValueError):
        snapshot(reports)


def test_corrupt_run(reports: Path) -> None:
    """Reject truncated metadata before building a view."""
    (reports / "reports/pipeline/pipeline_run_summary.json").write_bytes(b"{")
    with pytest.raises(json.JSONDecodeError):
        snapshot(reports)


def test_untrusted_label(reports: Path) -> None:
    """Reject injected text even with consistent hashes across all manifests."""
    path = reports / "reports/analysis/country_performance.csv"
    data = path.read_bytes().replace(b"United Kingdom", b"<script>alert(1)</script>")
    path.write_bytes(data)
    run = reports / "reports/pipeline/pipeline_run_summary.json"
    doc = json.loads(run.read_bytes())
    summary = path.with_name("analysis_summary.json")
    chart = reports / "reports/charts/visualization_manifest.json"
    analysis = json.loads(summary.read_bytes())
    manifest = json.loads(chart.read_bytes())
    digest = hashlib.sha256(data).hexdigest()
    analysis["analytical_csv_sha256"][path.name] = digest
    summary.write_text(json.dumps(analysis))
    manifest["analytical_input_sha256"][path.name] = digest
    manifest["analysis_run_id"] = hashlib.sha256(summary.read_bytes()).hexdigest()
    chart.write_text(json.dumps(manifest))
    for stage in doc["stages"]:
        outputs = stage["output_artifacts"]
        for file in (path, summary, chart):
            name = file.relative_to(reports).as_posix()
            if name in outputs:
                outputs[name] = hashlib.sha256(file.read_bytes()).hexdigest()
    run.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="Invalid aggregate"):
        snapshot(reports)


def test_async_navigation(reports: Path) -> None:
    """Exercise a real shell with a gated worker, offline health and shutdown."""
    pytest.importorskip("PySide6")
    code = """
from pathlib import Path
import sys, threading
from PySide6.QtTest import QTest
from PySide6.QtCore import QObject, QEventLoop, QTimer
from PySide6.QtQuick import QQuickWindow
from datarefine.gui import application as gui
gui.QtWebEngineQuick.initialize()
app = gui.QGuiApplication([])
calls = []
gate = threading.Event()
def offline(*args):
    calls.append(1)
    gate.wait(3)
    raise OSError('private')
gui.check_connection = offline
gui.load_database_settings = lambda: None
engine = gui.create_window(Path(sys.argv[1]))
win = engine.rootObjects()[0]
assert isinstance(win, QQuickWindow)
win.refreshRequested.emit()
assert win.property('busy')
win.setProperty('page', 4)
win.setProperty('reduced', True)
win.resize(800,600)
QTest.qWait(250)
assert win.property('collapsed') and win.property('page') == 4
win.setProperty('collapsed',False)
assert not win.property('collapsed')
loop = QEventLoop()
win.busyChanged.connect(loop.quit)
QTimer.singleShot(10000, loop.quit)
gate.set()
if win.property('busy'):
    loop.exec()
assert not win.property('busy'), win.property('phase')
assert len(calls)==1 and win.property('phase')=='Ready'
assert not win.property('snapshot')['online']
win.setProperty('page',0)
QTest.qWait(250)
assert win.findChild(QObject,'overview').property('slim')
win.refreshRequested.emit()
win.close()
engine.controller.pool.waitForDone()
del win,engine
"""
    subprocess.run([sys.executable, "-c", code, str(reports)], check=True, timeout=60)
