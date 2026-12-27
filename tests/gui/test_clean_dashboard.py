"""Historical cleaning projections, trust boundaries and Qt regression tests."""

import json
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest

from datarefine.config import PROJECT_ROOT
from datarefine.gui import clean_data as cd
from datarefine.gui.clean_views import clean_snapshot
from datarefine.gui.page_export import destination, publish_csv


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """Isolate only dashboard inputs for destructive checks."""
    for name in (
        *cd.read_files(PROJECT_ROOT),
        "quality/quality_profile.json",
        "quality/quality_profile.md",
        "quality/dataset_metadata.json",
        "quality/profile_distributions.json",
    ):
        target = tmp_path / "reports" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PROJECT_ROOT / "reports" / name, target)
    return tmp_path


def test_populations() -> None:
    """Check the projected counts separately from input validation."""
    view = clean_snapshot(PROJECT_ROOT)
    sections = view["sections"]
    assert len(sections) == 11
    cards = [dict(s["cards"]) for s in sections]
    n = int(cards[0]["Input lines"])
    assert n == int(cards[0]["Processed"])
    assert Decimal(cards[0]["Retention %"]) == 100
    blank, filled, left, rate = cards[3].values()
    assert int(blank) == int(filled) + int(left)
    assert round(100 * Decimal(filled) / Decimal(blank), 2) == Decimal(rate)
    assert int(cards[4]["Remove · retained"]) + int(cards[4]["Remove · excluded"]) == n
    actual, alternative, error = sections[4]["rows"]
    assert Decimal(actual[2]) - Decimal(alternative[2]) == Decimal(alternative[3])
    assert error[1:] == ["Not available"] * 3
    assert sum(x[1] for x in sections[6]["plots"][0]["rows"]) == n
    q, p, either, both = map(int, cards[7].values())
    assert q + p - both == either and both <= min(q, p)
    raw, processed, db, difference = map(Decimal, cards[9].values())
    assert raw == processed == db and raw - processed == difference
    assert [o["id"] for o in view["operations"]] == list(
        range(1, len(view["operations"]) + 1)
    )
    assert all(len(c["rows"]) <= 8 for s in sections for c in s["plots"])


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("cleaning_summary.row_reconciliation.removed", 1),
        ("cleaning_summary.row_reconciliation.quarantined", True),
        ("cleaning_summary.retention_percentage", "99.99"),
        ("cleaning_summary.missing_values.descriptions_recovered", -1),
        ("cleaning_summary.text_quality.raw_rows_requiring_normalization", 10**12),
        ("cleaning_summary.financial_reconciliation.difference", "0.001"),
        ("cleaning_operations.input_rows", 0),
        ("cleaning_operations.duplicate_policy", "remove"),
        ("cleaning_operations.operations.0.rule_applied", "<script>bad()</script>"),
        ("cleaning_operations.operations.0.step_name", "javascript:bad()"),
        ("cleaning_operations.operations.0.execution_duration_seconds", float("inf")),
        ("cleaning_operations.classification_counts.sale_candidate", False),
        ("cleaning_operations.price_outliers", 10**12),
        ("cleaned_profile.distinct_pseudonymous_customers", -1),
        ("cleaned_profile.audit_run_id", "a" * 32),
        ("duplicate_policy_comparison.remove.rows", 0),
        ("database_reconciliation.database_financial.signed", "NaN"),
        ("database_load_summary.run_id", "b" * 32),
        ("analysis_summary.processed_sha256", "c" * 64),
        ("run.source_sha256", "d" * 64),
        ("cleaning_log", "unexpected,header\n"),
        ("before_after_comparison", "field,amount\n=bad(),0"),
    ],
)
def test_inconsistent(path: str, value: object) -> None:
    """Exercise semantic rejection after the digest layer."""
    p, _ = cd.profile_data.load(PROJECT_ROOT)
    data = cd.checked(cd.read_files(PROJECT_ROOT))
    *keys, field = path.split(".")
    item = data
    for key in keys:
        item = item[int(key) if key.isdigit() else key]
    assert field in item
    item[field] = value
    with pytest.raises(ValueError):
        cd.validate(data, p)


def test_file_boundary(root: Path) -> None:
    """Separate missing, size, checksum, path and JSON failures."""
    path = root / "reports/quality/cleaning_log.csv"
    path.write_bytes(b"x" * 512001)
    with pytest.raises(ValueError, match="too large"):
        clean_snapshot(root)
    path.write_bytes(b"bad")
    with pytest.raises(cd.Stale):
        clean_snapshot(root)
    path.unlink()
    with pytest.raises(FileNotFoundError):
        clean_snapshot(root)
    with pytest.raises(ValueError):
        cd._read(root, "../../forbidden")
    raw = cd.read_files(PROJECT_ROOT)
    raw["pipeline/pipeline_run_summary.json"] = b"{"
    with pytest.raises(json.JSONDecodeError):
        cd.checked(raw)


def test_no_private_metadata(root: Path) -> None:
    """Unapproved attributes cannot become labels, data or links."""
    path = root / "reports/pipeline/pipeline_run_summary.json"
    run = json.loads(path.read_bytes())
    tokens = [
        "test-id-private",
        "f" * 64,
        "secret-example",
        "HMAC_KEY_TEST",
        "../../private",
        "<img onerror=bad>",
    ]
    run["private"] = tokens
    path.write_text(json.dumps(run))
    assert not any(token in json.dumps(clean_snapshot(root)) for token in tokens)


def test_export_contract(tmp_path: Path) -> None:
    """The bridge accepts only distinct, in-range operation IDs."""
    pytest.importorskip("PySide6")
    from datarefine.gui.clean_controller import HEADERS, LIMIT, audit_rows

    records = clean_snapshot(PROJECT_ROOT)["operations"]
    for invalid in ([], [0], [True], [1, 1], [LIMIT + 1], list(range(1, LIMIT + 2))):
        with pytest.raises(ValueError):
            audit_rows(records, invalid)
    records[0].update(rule=" =UNTRUSTED", private="never-export")
    rows = audit_rows(records, [2, 1])
    assert rows[1][HEADERS.index("rule")].startswith("'")
    assert "never-export" not in repr(rows)
    path = tmp_path / "out.csv"
    path.write_bytes(b"previous")
    stop = Event()
    with pytest.raises(InterruptedError):
        publish_csv(
            list(HEADERS), rows, path, destination(path), stop, lambda _: stop.set()
        )
    assert path.read_bytes() == b"previous" and list(tmp_path.iterdir()) == [path]
    stop.clear()
    publish_csv(list(HEADERS), rows, path, destination(path), stop, lambda _: None)
    assert path.read_text("utf-8-sig").splitlines()[1].startswith("2,")


def test_clean_window(root: Path) -> None:
    """Verify the real QML page and chart bridge with isolated artifacts."""
    pytest.importorskip("PySide6")
    code = """
from pathlib import Path
from threading import Event, Timer
import sys
from PySide6.QtCore import QObject,QEventLoop,QTimer,QUrl,QPointF
from PySide6.QtQuick import QQuickWindow
from datarefine.gui import application as gui,clean_controller as cc
gui.QtWebEngineQuick.initialize()
app=gui.QGuiApplication([])
gate=Event()
real=cc.clean_snapshot
def held(path):
    gate.wait(5)
    return real(path)
cc.clean_snapshot=held
root=Path(sys.argv[1])
e=gui.create_window(root)
w=e.rootObjects()[0]
def find(name):return w.findChild(QObject,name)
v=find("cleanPage")
def wait(test):
    loop=QEventLoop()
    timer=QTimer()
    timer.timeout.connect(lambda:loop.quit() if test() else None)
    timer.start(25)
    QTimer.singleShot(12000,loop.quit)
    loop.exec()
    timer.stop()
    assert test()
w.setProperty("reduced",True)
w.setProperty("page",3)
assert v.property("loading")
v.refresh()
e.cleaning.refresh()
e.cleaning.publish(0,{},"stale")
assert v.property("loading") and e.cleaning.token==1
gate.set()
def rendered():
    chart=find("cleanPlot")
    return chart is not None and chart.property("title")=="Profile "+str(v.property("serial"))
wait(rendered)
plot=find("cleanPlot")
cards=[k for k in find("cleanCards").childItems() if k.property("amount")]
assert len(cards)==8 and all(k.property("value")==float(k.property("amount")) for k in cards)
for i in range(1,11):
    old=v.property("serial")
    v.setProperty("section",i)
    if i in (2,10):
        panel=find("auditSteps")
        panel.setProperty("opened",2)
        assert panel.property("opened")==2
        panel.setProperty("query","no such operation")
        assert panel.property("filtered").toVariant()==[]
        panel.setProperty("query","description")
        panel.setProperty("group","Normalization")
        panel.setProperty("order",1)
        rows=panel.property("filtered").toVariant()
        assert rows and all(r["group"]=="Normalization" for r in rows)
        assert rows==sorted(rows,key=lambda r:-r["affected"])
        if i==10:
            panel.setProperty("reports",True)
            assert panel.property("reports")
            path=root/"audit.csv"
            e.cleaning.save(QUrl.fromLocalFile(str(path)),[r["id"] for r in rows])
            wait(lambda:not e.cleaning.writing)
            assert len(path.read_text("utf-8-sig").splitlines())==len(rows)+1
    elif i!=8:
        wait(lambda:v.property("serial")>old and rendered())
        assert plot==find("cleanPlot")
        assert 0<plot.mapToScene(QPointF()).y()<w.height()
        if i==3:
            old=v.property("serial")
            v.setProperty("tab",1)
            wait(lambda:v.property("serial")>old and rendered())
w.resize(820,680)
wait(lambda:v.property("compact"))
e.cleaning.root=root/"missing"
v.refresh()
wait(lambda:not v.property("loading"))
assert "Missing" in v.property("error") and not e.cleaning.records
e.cleaning.root=root
v.refresh()
wait(lambda:not v.property("loading"))
assert not v.property("error")
gate.clear()
v.refresh()
QTimer.singleShot(30,w.close)
Timer(.4,gate.set).start()
QTimer.singleShot(5000,app.quit)
app.exec()
assert not e.cleaning.pool.activeThreadCount() and not w.isVisible()
del plot,v,w,e
"""
    subprocess.run([sys.executable, "-c", code, str(root)], check=True, timeout=65)
