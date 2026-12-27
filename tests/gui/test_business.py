"""Retail contracts and isolated generation replacement in native Qt."""

import csv
import hashlib
import json
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from datarefine.config import PROJECT_ROOT
from datarefine.currency import sterling
from datarefine.gui import business_data as bd
from datarefine.gui.business_views import Business, Table, load_business


def copy_reports(root: Path) -> None:
    """Use only aggregate reports in the isolated test workspace."""
    for name in [
        bd.SUMMARY,
        bd.DB,
        bd.RUN,
        bd.MANIFEST,
        bd.AUDIT,
        *("analysis/" + x for x in bd.OUTPUTS.values()),
    ]:
        dst = root / "reports" / name
        dst.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(PROJECT_ROOT / "reports" / name, dst)


def second_generation(root: Path) -> None:
    """Isolated synthetic redistribution between two segments, with fixed totals."""
    folder = root / "reports"
    runpath = folder / bd.RUN
    run = json.loads(runpath.read_bytes())
    summary = folder / bd.SUMMARY
    s = json.loads(summary.read_bytes())
    mp = folder / bd.MANIFEST
    manifest = json.loads(mp.read_bytes())
    name = bd.OUTPUTS[bd.QUERIES[6]]
    path = folder / "analysis" / name
    groups = s["rfm_segments"]
    for row, delta in zip(groups[:2], (10, -10), strict=True):
        row["customer_count"] += delta
        row["average_customer_monetary"] = str(
            Decimal(row[bd.G]) / row["customer_count"]
        )
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=bd.SCHEMAS[bd.QUERIES[6]])
        writer.writeheader()
        writer.writerows(groups)

    def digest(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    manifest["analytical_input_sha256"][name] = s["analytical_csv_sha256"][name] = (
        digest(path)
    )
    summary.write_text(json.dumps(s), encoding="utf-8")
    ids = run["component_run_ids"]
    ids["analysis"] = manifest["analysis_run_id"] = digest(summary)
    ids["visualization"] = manifest["visualization_run_id"] = digest(path)[:32]
    mp.write_text(json.dumps(manifest), encoding="utf-8")
    for stage in run["stages"]:
        for key in ("input_artifacts", "output_artifacts"):
            for file in [summary, path, mp]:
                ref = file.relative_to(root).as_posix()
                if ref in stage[key]:
                    stage[key][ref] = digest(file)
        if stage["key"] in ("visualization", "analysis"):
            stage["component_run_id"] = ids[stage["key"]]
    runpath.write_text(json.dumps(run), encoding="utf-8")


@pytest.fixture(scope="module")
def retail() -> Business:
    return load_business(PROJECT_ROOT)


def test_reconcile(retail: Business) -> None:
    """Displayed bridge, exact monthly values and duplicate sensitivity."""
    chart = retail.charts[0][2]
    gross, negative, net, other, signed = map(Decimal, chart["rows"])
    assert gross + negative == net and net + other == signed
    assert sum(Decimal(r[bd.S]) for r in retail.tables[0][0].rows) == signed
    assert retail.info["compare"][0][1] == sterling(gross)
    assert retail.info["currency"] == "GBP"
    rates = retail.charts[0][1]["rows"]
    assert rates[:2] == [None, None] and rates[-1] is None
    assert any(Decimal(v) < 0 for v in rates if v)


@pytest.mark.parametrize("which", [0, 1, 2])
def test_rank(retail: Business, which: int) -> None:
    """Each ranking and exact sort uses the entire approved population."""
    for section in [1, 3]:
        for limit in (5, 10, 20):
            view, table, rows = retail.view(
                section, 0, which, limit, "", [1, 3, 2][which], True, 0
            )
            assert len(view["chart"]["rows"]) == limit
            assert [x[0] for x in view["chart"]["rows"]] == [
                r[table.fields[0]] for r in rows[:limit]
            ]
            assert len(rows) == 25
            assert table.select("no such label", 0, False, 0) == ([], 0)
    assert retail.tables[3][0].select("eire", 0, False, 0)[0][0]["country"] == "EIRE"


def test_pareto_and_ratios(retail: Business) -> None:
    """Verify first crossings and ratios over 100 percent without capping."""
    curve = retail.charts[1][1]
    for rank, pct in zip(curve["cuts"], (50, 80, 90), strict=True):
        assert Decimal(next(x[1] for x in curve["rows"] if x[0] == rank)) >= pct
    chart = retail.view(1, 2, 0, 5, "", 1, True, 0)[0]["chart"]
    assert Decimal(chart["rows"][0][1]) > 100
    assert all(int(r["units_sold"]) >= 100 for r in retail.tables[1][2].rows)


def test_customers_and_countries(retail: Business) -> None:
    """Buyer and market shares use different denominators."""
    groups, bands = retail.tables[2]
    assert sum(int(r["customer_count"]) for r in groups.rows) == sum(
        int(r["customer_count"]) for r in bands.rows
    )
    assert sum(Decimal(r[bd.G]) for r in groups.rows) == sum(
        Decimal(r[bd.G]) for r in bands.rows
    )
    assert abs(sum(Decimal(r[bd.H]) for r in retail.tables[3][0].rows) - 100) < Decimal(
        "0.000001"
    )
    for table in (groups, bands):
        assert all(
            "customer_key" not in r and "customer_id" not in r for r in table.rows
        )


@pytest.mark.parametrize(
    ("index", "field", "bad"),
    [
        (0, bd.C, "NaN"),
        (0, bd.G, "1.001"),
        (1, bd.H, "-1"),
        (2, "reference_description", "<script>alert(1)</script>"),
        (2, "stock_code", "javascript:bad"),
        (3, "customer_count", "9999999"),
        (4, "gross_growth_pct", "0"),
        (5, bd.R, "-1"),
        (6, "segment", "x" * 64),
        (7, "products_to_80_pct", "1"),
    ],
)
def test_bad_semantics(index: int, field: str, bad: str) -> None:
    data = bd.read(PROJECT_ROOT)
    data[4][index][0][field] = bad
    with pytest.raises(ValueError):
        bd.validate(data)


def test_files(tmp_path: Path) -> None:
    copy_reports(tmp_path)
    report = tmp_path / "reports" / "analysis" / bd.OUTPUTS[bd.QUERIES[2]]
    report.write_bytes(b"broken")
    with pytest.raises(bd.Stale):
        load_business(tmp_path)
    report.write_bytes(b"x" * 512001)
    with pytest.raises(ValueError):
        load_business(tmp_path)
    report.unlink()
    with pytest.raises(FileNotFoundError):
        load_business(tmp_path)
    (tmp_path / "reports" / bd.RUN).write_text("{")
    with pytest.raises(ValueError):
        load_business(tmp_path)


def test_export(retail: Business) -> None:
    t = Table(("country", bd.N), ())
    headers, rows = t.export([{"country": " =bad", bd.N: "-3.750"}])
    assert headers[1].endswith("_GBP") and rows == [["' =bad", "-3.750"]]
    with pytest.raises(ValueError):
        t.export([{}] * 26)
    with pytest.raises(ValueError):
        retail.view(2, 0, 0, 999, "", 0, True, 0)
    with pytest.raises(ValueError):
        retail.view(1, 0, 0, 10, "", 99, True, 0)


def test_live_snapshot(tmp_path: Path, retail: Business) -> None:
    """Exercise the real native chart updates, shutdown and export adapter."""
    pytest.importorskip("PySide6")
    copy_reports(tmp_path)
    second_generation(tmp_path)
    alternate = load_business(tmp_path)
    assert alternate.info["identity"] != retail.info["identity"]
    assert alternate.info["cards"][2][-1] != retail.info["cards"][2][-1]
    code = """
import sys
from threading import Event, Timer
from pathlib import Path
from PySide6.QtCore import QObject,QTimer,QEventLoop,QUrl
from PySide6.QtQuick import QQuickWindow
from datarefine.gui import application as gui, business_controller as bc
gui.QtWebEngineQuick.initialize()
app=gui.QGuiApplication([])
gate=Event()
original=bc.load_business
def held(root):
    gate.wait(5)
    return original(root)
bc.load_business=held
e=gui.create_window(gui.PROJECT_ROOT)
w=e.rootObjects()[0]
v=w.findChild(QObject,"businessPage")
def wait(test):
    loop=QEventLoop()
    timer=QTimer()
    timer.timeout.connect(lambda:loop.quit() if test() else None)
    timer.start(30)
    QTimer.singleShot(14000,loop.quit)
    loop.exec()
    timer.stop()
    assert test()
def ready():
    plot=w.findChild(QObject,"businessPlot")
    return plot is not None and not v.property("loading") and plot.property("title")=="Profile "+str(v.property("serial"))
w.setProperty("reduced",True)
w.setProperty("page",5)
assert v.property("loading")
v.refresh()
e.analytics.publish(0,None,"stale")
assert e.analytics.busy and e.analytics.token==1
gate.set()
wait(ready)
plot=w.findChild(QObject,"businessPlot")
for i,j in [(5,1),(5,2),(6,0),(6,1),(6,2),(8,0),(8,1),(7,0)]:
    old=v.property("serial")
    if w.property("page")==i:v.change(j)
    else:w.setProperty("page",i)
    wait(lambda:v.property("serial")>old and ready())
    assert w.findChild(QObject,"businessPlot")==plot
assert v.property("payload").startswith("0")
before=v.property("payload")
previous=e.analytics.current
first=e.analytics.selection
temp=Path(sys.argv[1])
e.analytics.root=temp
v.refresh()
wait(ready)
assert e.analytics.current is not previous and before!=v.property("payload") and first!=e.analytics.selection
assert not v.property("error")
out=temp/"export.csv"
e.analytics.save(QUrl.fromLocalFile(str(out)))
wait(lambda:not e.analytics.writing)
assert "GBP" in out.read_text("utf-8-sig") and "customer_key" not in out.read_text("utf-8-sig")
v.setProperty("query","no matches")
v.applyView(False)
assert not e.analytics.selection
v.change(0)
w.resize(800,665)
wait(lambda:v.property("compact"))
saved=e.analytics.current
e.analytics.root=temp/"absent"
v.refresh()
wait(lambda:not v.property("loading"))
assert e.analytics.current is saved and not e.analytics.selection and "Missing" in v.property("error")
gate.clear()
v.refresh()
QTimer.singleShot(20,w.close)
Timer(.35,gate.set).start()
QTimer.singleShot(4000,app.quit)
app.exec()
assert not w.isVisible() and not e.analytics.pool.activeThreadCount()
del plot,v,w,e
"""
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], timeout=75, check=True)
