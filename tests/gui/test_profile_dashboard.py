"""Statistical, privacy and native rendering contracts for raw data profiling."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from datarefine.config import PROJECT_ROOT
from datarefine.gui.profile_data import load, validate
from datarefine.gui.profile_views import profile_snapshot, rate
from datarefine.gui.snapshot import Stale


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """Copy only the approved five files for destructive tests."""
    for name in (
        "pipeline/pipeline_run_summary.json",
        "quality/quality_profile.json",
        "quality/quality_profile.md",
        "quality/dataset_metadata.json",
        "quality/profile_distributions.json",
    ):
        target = tmp_path / "reports" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PROJECT_ROOT / "reports" / name, target)
    return tmp_path


def test_reconcile() -> None:
    """Independent display totals, populations and aggregate-only projections."""
    view = profile_snapshot(PROJECT_ROOT)
    n = view["total"]
    cards = view["cards"]
    assert view["sections"][1][2]["rows"][3] == cards[1][2]
    assert sum(view["sections"][1][2]["rows"]) == n
    assert sum(cards[2][:2]) == n and cards[2][3] >= 2 * cards[2][2]
    assert sum(v for _, v in view["sections"][0][0]["rows"]) == n
    assert all(sum(v for _, v in c["rows"]) == n for c in view["sections"][6])
    for i, item in enumerate(view["sections"][3]):
        assert all(len(h["counts"]) <= 80 for h in item["modes"])
        assert sum(item["modes"][0]["counts"]) == sum(item["modes"][1]["counts"]) == n
        assert sum(item["modes"][2]["counts"]) + cards[4][i * 2] == n
        assert cards[4][i * 2 + 1] == round(100 * cards[4][i * 2] / n, 2)
    assert rate(1, 100000) == "<0.01%" and rate(1, 4) == "25.00%"
    assert view["columns"][6]["chart"] is None
    assert all(c["blank"] + c["valid"] == n for c in view["columns"])
    assert len(json.dumps(view)) < 64000
    assert all(
        k not in json.dumps(view)
        for k in ("customer_key", "processed_sha256", "CUSTOMER_HMAC_KEY")
    )


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        ("row_count", True),
        ("column_names", ["Unknown"]),
        ("rows_with_any_blank", 0),
        ("extended.rows_with_multiple_blank_fields", 0),
        ("extended.blank_percent_of_rows_per_column.Description", 100.1),
        ("duplicate_rows_after_first", 10**9),
        ("extended.business_integrity.rows_in_repeated_invoice_stock_pairs", 5),
        ("extended.numeric_descriptive.Quantity.mean", float("nan")),
        ("extended.numeric_descriptive.Price.standard_deviation_sample", -1),
        ("extended.numeric_descriptive.Quantity.quartiles.q3", -1),
        ("extended.numeric_descriptive.Quantity.iqr", 0),
        ("extended.numeric_descriptive.Price.iqr_lower_fence", 0),
        ("extended.numeric_descriptive.Price.lower_whisker", -3.1),
        ("extended.numeric_descriptive.Quantity.upper_whisker", 23.5),
        ("extended.numeric_descriptive.Quantity.iqr_outlier_count", 10**8),
        ("extended.numeric_descriptive.Price.signed_log1p_histogram.counts.0", -1),
        ("extended.date_analysis.monthly_row_counts.2009-12", 12),
        ("extended.date_analysis.hourly_row_counts.7", 0),
        ("invoice_date.latest", "2011-12-09T12:50:00+03:00"),
        ("extra.bins.Price.central.counts.1", 1000000),
        ("extra.bins.Quantity.linear.edges.2", 1),
        ("extra.categories.Country.total", 2),
        ("extra.categories.Country.top.0.1", 10**9),
        ("extra.categories.StockCode.top.0.0", "<script>alert(1)</script>"),
        ("extra.categories.Description.top.0.0", "a" * 64),
        ("extra.categories.Invoice.top.0.0", "javascript:alert(1)"),
    ],
)
def test_invalid_statistic(path: str, bad: object) -> None:
    """Exercise schema and statistical checks even if file hashes are trusted."""
    p, d = load(PROJECT_ROOT)
    node = {**p, "extra": d}
    parts = path.split(".")
    for k in parts[:-1]:
        node = node[int(k) if isinstance(node, list) else k]
    key = parts[-1]
    node[int(key) if isinstance(node, list) else key] = bad
    if len(parts) == 1:
        p[key] = bad
    with pytest.raises(ValueError):
        validate(p, d)


def test_invalid_artifacts(root: Path) -> None:
    """Missing, damaged, oversized and mismatched reports are never published."""
    path = root / "reports/quality/profile_distributions.json"
    raw = path.read_bytes()
    path.unlink()
    with pytest.raises(FileNotFoundError):
        profile_snapshot(root)
    for body in (b"{", b" " * 512001, b'{"data":1,"data":2}'):
        path.write_bytes(body)
        with pytest.raises(ValueError):
            profile_snapshot(root)
    path.write_bytes(raw + b" ")
    doc = json.loads(raw)
    doc["data"]["source"] = "0" * 64
    path.write_text(json.dumps(doc))
    with pytest.raises(Stale):
        profile_snapshot(root)
    path.write_bytes(raw)
    run = root / "reports/pipeline/pipeline_run_summary.json"
    manifest = json.loads(run.read_bytes())
    manifest["source_sha256"] = manifest["processed_sha256"]
    run.write_text(json.dumps(manifest))
    with pytest.raises(Stale):
        profile_snapshot(root)


def test_paths_and_redaction(root: Path) -> None:
    """Ignore unexpected content and reject file substitution."""
    run = root / "reports/pipeline/pipeline_run_summary.json"
    doc = json.loads(run.read_bytes())
    doc["ignored"] = {
        "password": "private-test-token",
        "customer": "b" * 64,
        "path": "../../secret",
    }
    run.write_text(json.dumps(doc))
    view = json.dumps(profile_snapshot(root))
    assert (
        "private-test-token" not in view
        and "b" * 64 not in view
        and "../../secret" not in view
    )
    path = root / "reports/quality/quality_profile.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(Stale):
        profile_snapshot(root)


def test_profile_window(root: Path) -> None:
    """Exercise the real event loop, chart updates, error recovery and draining."""
    pytest.importorskip("PySide6")
    code = """
from pathlib import Path
from threading import Event
import sys
from PySide6.QtCore import QObject,QEventLoop,QTimer
from PySide6.QtQuick import QQuickWindow
from datarefine.gui import application as gui,profile_controller as pc
gui.QtWebEngineQuick.initialize()
app=gui.QGuiApplication([])
gate=Event()
calls=[]
original=pc.profile_snapshot
def held(root):
    calls.append(1)
    gate.wait(3)
    return original(root)
pc.profile_snapshot=held
e=gui.create_window(Path(sys.argv[1]))
w=e.rootObjects()[0]
v=w.findChild(QObject,'profilePage')
def wait(predicate):
    loop=QEventLoop()
    timer=QTimer()
    timer.timeout.connect(lambda:loop.quit() if predicate() else None)
    timer.start(30)
    QTimer.singleShot(12000,loop.quit)
    loop.exec()
    timer.stop()
    assert predicate()
w.setProperty('reduced',True)
w.setProperty('page',2)
assert v.property('loading')
e.profiles.refresh()
e.profiles.publish(0,{},'stale')
assert v.property('loading')
gate.set()
def rendered():
    plot=w.findChild(QObject,'profilePlot')
    return plot is not None and plot.property('title')=='Profile '+str(v.property('serial'))
wait(rendered)
assert calls==[1] and not v.property('error')
cards=w.findChild(QObject,"profileCards")
items=[item for item in cards.childItems() if item.objectName().startswith("profileKpi")]
assert len(items)==8 and all(item.property("opacity")==1 for item in items)
assert all(item.property("value")==float(item.property("amount")) for item in items)
plot=w.findChild(QObject,'profilePlot')
for section,tab in [(1,2),(2,0),(3,1),(4,0),(5,0),(6,1),(7,1)]:
    old=v.property('serial')
    v.setProperty('section',section)
    v.setProperty('tab',tab)
    if section==5:v.setProperty('column',3)
    wait(lambda:v.property('serial')>old and rendered())
    assert w.findChild(QObject,'profilePlot')==plot
    if section==3:
        old=v.property("serial")
        v.setProperty("histogramScale",2)
        wait(lambda:v.property("serial")>old and rendered())
w.resize(790,640)
wait(lambda:v.property('compact'))
e.profiles.root=Path(sys.argv[1])/'absent'
v.refresh()
wait(lambda:not v.property('loading'))
assert 'Missing' in v.property('error')
e.profiles.root=Path(sys.argv[1])
v.refresh()
wait(lambda:not v.property('loading'))
assert not v.property('error')
gate.clear()
v.refresh()
QTimer.singleShot(30,w.close)
import threading
threading.Timer(.4,gate.set).start()
QTimer.singleShot(5000,app.quit)
app.exec()
assert not e.profiles.pool.activeThreadCount() and not w.isVisible()
del plot,v,w,e
"""
    subprocess.run([sys.executable, "-c", code, str(root)], timeout=75, check=True)
