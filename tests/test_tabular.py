"""Phase 19. Synthetic sources only, isolated database integration by opt-in."""

import json
import os
import zipfile
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from datarefine.tabular import Issue
from datarefine.tabular import library as lib
from datarefine.tabular import storage as db
from datarefine.tabular.charts import chart
from datarefine.tabular.engine import analyze, statistics
from datarefine.tabular.source import OPTIONS, capture, identity, infer, parse, read


def noop(*_args) -> None:
    pass


def example(tmp_path: Path) -> tuple:
    """Projected fields exclude the private fourth column."""
    f = tmp_path / "source.csv"
    f.write_text(
        "code,amount,units,email,region,day\n001,1.230,1,abc@example.invalid, East ,2025-01-01\n002,2.340,2,,West,2025-01-02\n002,2.340,2,,West,2025-01-02\n003,3.450,3,,North,2025-02-01\n004,500.000,4,,North,2025-03-01\n",
        encoding="utf8",
    )
    info, rows = read(f, {}, False)
    cols = [
        infer(label, list(values), info["options"])
        for label, values in zip(info["labels"], zip(*rows, strict=True), strict=True)
    ]
    for c in cols:
        c.pop("sample")
    cols[1].update(role="Currency", currency="EUR", additive=True)
    cols[4].update(policy="Trim", role="Category")
    cols[0]["key"] = True
    info.update(columns=cols, drop=True)
    return f, info, rows, analyze(info, rows, cols, True)


def test_generic(tmp_path: Path) -> None:
    f, c, rows, (r, t, a) = example(tmp_path)
    assert r["processed"] == 4 and r["removed"] == 1 and a["removed"] == [3]
    assert r["keyDuplicates"] == r["duplicates"] == r["groups"] == 1
    assert r["missing"] == r["incomplete"] == 4 and r["afterMissing"] == 0
    assert r["columns"][1]["outliers"] == 1
    assert r["columns"][1]["delta"] == "-2.340"
    assert t[0][1] == "001" and t[0][2] == "1.230" and t[0][4] == "East"
    assert "abc@" not in json.dumps([r, t, a])
    assert "mean" not in r["columns"][0] and "top" not in r["columns"][3]
    assert r["columns"][5]["last"] == "2025-03-01"
    assert analyze(c, rows, c["columns"], False)[0]["processed"] == 5
    assert f.exists()


@pytest.mark.parametrize(
    ("mode", "x"),
    [
        ("Histogram", 1),
        ("Box plot", 2),
        ("Correlation", 1),
        ("Scatter", 1),
        ("Timeline", 4),
        ("Frequency", 3),
        ("Missing", 0),
        ("Duplicates", 0),
        ("Cleaning", 0),
    ],
)
def test_plot(tmp_path: Path, mode: str, x: int) -> None:
    r, t, _ = example(tmp_path)[3]
    obj = chart(r, t, {"mode": mode, "x": x, "y": 2})
    assert obj["values"] and "abc@" not in json.dumps(obj)
    if mode in ("Histogram", "Timeline", "Frequency"):
        assert sum(obj["values"]) == 4
    if mode == "Correlation":
        assert 0 < obj["values"][1][2] < 1 and "4 complete" in obj["note"]


@pytest.mark.parametrize("mode", ["Histogram", "Correlation", "Scatter", "Arbitrary"])
def test_unsupported(tmp_path: Path, mode: str) -> None:
    r, t, _ = example(tmp_path)[3]
    with pytest.raises(Issue):
        chart(r, t, {"mode": mode, "x": 0, "y": 1})


def test_constant(tmp_path: Path) -> None:
    r, t, _ = example(tmp_path)[3]
    for row in t:
        row[2] = "7"
    with pytest.raises(Issue):
        chart(r, t, {"mode": "Correlation", "x": 1, "y": 2})
    assert statistics([Decimal(1)] * 6)["outliers"] == 0
    assert "outliers" not in statistics([Decimal(1)])
    assert not statistics([])


@pytest.mark.parametrize(
    ("values", "kind"),
    [
        (["00123"], "Identifier"),
        (["1", "x"], "Mixed"),
        (["yes", "no"], "Boolean"),
        (["1.2e-6"], "Float"),
        (["2024-01-01 00:00:00"], "Datetime"),
        (["", ""], "Unknown"),
    ],
)
def test_types(values: list, kind: str) -> None:
    assert infer("field", values, OPTIONS)["kind"] == kind
    assert infer("phone", ["0191"], OPTIONS)["sample"] == ["••••"]


def test_parser(tmp_path: Path) -> None:
    p = tmp_path / "book.csv"
    p.write_bytes('intro\nA;A;Note\n1.250,125;NA;"café;\npart"\n'.encode("cp1252"))
    info, rows = read(
        p,
        {
            "header": 2,
            "encoding": "cp1252",
            "delimiter": ";",
            "decimal": ",",
            "thousands": ".",
            "tokens": "NA",
        },
        False,
    )
    assert info["duplicateHeaders"] == 1 and rows[0][-1] == "café;\npart"
    assert parse(rows[0][0], "Decimal", info["options"]) == Decimal("1250.125")
    assert str(parse("31/12/2025", "Date", dict(OPTIONS, date="DMY"))) == "2025-12-31"
    assert read(p, info["options"], True)[1] == rows


@pytest.mark.parametrize(
    "bad", ["a,b\n1\n", 'a,b\n1,"unfinished', "a,b\n", "a,b\nx,\x00\n"]
)
def test_malformed(tmp_path: Path, bad: str) -> None:
    import csv

    p = tmp_path / "bad.csv"
    p.write_text(bad)
    with pytest.raises((Issue, csv.Error)):
        read(p, {}, False)


def test_sheet(tmp_path: Path) -> None:
    p = tmp_path / "test.xlsx"
    w = openpyxl.Workbook()
    w.active.append(["field"])
    w.active.append(["=1+1"])
    w.create_sheet("hidden").sheet_state = "hidden"
    s = w.create_sheet("Safe")
    s.append(["id", "Value"])
    s.append(["001", None])
    w.save(p)
    with pytest.raises(Issue):
        read(p, {}, False)
    info, rows = read(p, {"sheet": 1}, False)
    assert (
        info["worksheet"] == "Safe"
        and len(info["sheets"]) == 2
        and rows == [["001", None]]
    )


@pytest.mark.parametrize(
    "member",
    ["xl/vbaProject.bin", "../evil.xml", "xl/externalLinks/target.xml", "workbook.xml"],
)
def test_workbook_guard(tmp_path: Path, member: str) -> None:
    p = tmp_path / "bad.xlsx"
    with zipfile.ZipFile(p, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(member, b"x" * 500000 if member == "workbook.xml" else b"test")
    with pytest.raises(Issue):
        read(p, {}, True)


def test_wide(tmp_path: Path) -> None:
    p = tmp_path / "wide.csv"
    for width in (80, 81):
        p.write_text((",".join(map(str, range(width))) + "\n") * 2)
        if width == 80:
            assert len(read(p, {}, False)[0]["labels"]) == 80
        else:
            with pytest.raises(Issue):
                read(p, {}, False)


def test_transform(tmp_path: Path) -> None:
    _, cfg, rows, _ = example(tmp_path)
    cols = cfg["columns"]
    rows[0][1] = ""
    rows[1][2] = "bad"
    cols[1].update(policy="Fill constant", constant="0.001")
    cols[2].update(policy="Quarantine invalid")
    r, t, a = analyze(cfg, rows, cols, False)
    assert t[0][2] == "0.001" and a["quarantined"] == [2] and r["invalid"] == 1
    cols[0]["policy"] = "Fill constant"
    with pytest.raises(Issue):
        analyze(cfg, rows, cols, False)


def test_capture_and_drift(tmp_path: Path) -> None:
    f, c, _, _ = example(tmp_path)
    target = tmp_path / "copy.csv"
    capture(f, target, 0)
    f.write_text(f.read_text().replace("amount", "different"))
    with pytest.raises(Issue, match="drift"):
        lib.review(f, c, c["columns"], True, noop, noop)
    assert "amount" in target.read_text()
    with pytest.raises(Issue):
        identity(tmp_path / "file.exe")
    with pytest.raises(Issue):
        db.token("abc; DROP")
    with pytest.raises(Issue):
        db.query(tmp_path, "", c["columns"], 3, "Rows", 0)


def test_failed_generation(tmp_path: Path, monkeypatch) -> None:
    f, c, _, proposal = example(tmp_path)
    home, s = lib.create(tmp_path, "Synthetic", f)
    s["active"] = "a" * 32
    lib.write_state(home, s)
    monkeypatch.setattr(db, "start", noop)
    monkeypatch.setattr(db, "load", noop)
    monkeypatch.setattr(db, "verify", noop)
    original = lib.write_state

    def fail(root, record):
        if not record["pending"]:
            raise OSError
        original(root, record)

    with monkeypatch.context() as m:
        m.setattr(lib, "write_state", fail)
        with pytest.raises(OSError):
            lib.publish(home, s, f, c, proposal, "test", noop, noop)
    old = lib.state(home)
    assert old["active"] == "a" * 32 and old["pending"]
    lib.recover(home, old)
    assert not old["pending"] and old["active"] == "a" * 32

    def cancel():
        raise InterruptedError

    with pytest.raises(InterruptedError):
        lib.publish(home, old, f, c, proposal, "test", cancel, noop)
    assert not lib.state(home)["pending"]


@pytest.mark.skipif(
    os.getenv("DATAREFINE_TEST_TABLES") != "1", reason="opt-in disposable PostgreSQL"
)
def test_postgres(tmp_path: Path) -> None:
    f, c, _, proposal = example(tmp_path)
    home, s = lib.create(tmp_path, "Integration", f)
    try:
        v = lib.publish(home, s, f, c, proposal, "test", noop, noop)
        assert db.query(home, v["active"], v["profile"]["columns"], 1, "Counts", 0)[
            "rows"
        ] == [["4", "0"]]
        assert lib.open_version(home, lib.state(home), noop)[1] == proposal[1]
        (home / v["active"] / "profile.json").write_text("{}")
        with pytest.raises(Issue):
            lib.open_version(home, lib.state(home), noop)
    finally:
        db.remove(home)


def test_sheet_list_before_formula(tmp_path: Path) -> None:
    """A bad first sheet cannot prevent selecting a different worksheet."""
    p = tmp_path / "two.xlsx"
    w = openpyxl.Workbook()
    w.active.append(["bad"])
    w.active.append(["=2*3"])
    second = w.create_sheet("Measurements")
    second.append(["value"])
    second.append([10])
    w.save(p)
    _, book = lib.prepare(p, tmp_path / "sample.xlsx", {}, noop)
    assert len(book["sheets"]) == 2 and "columns" not in book
    _, preview = lib.prepare(p, tmp_path / "chosen.xlsx", {"sheet": 1}, noop)
    assert preview["worksheet"] == "Measurements" and preview["count"] == 1


def test_controller_lifecycle(tmp_path: Path) -> None:
    """A busy worker refuses duplicate requests and a closed controller ignores delivery."""
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QCoreApplication, QObject

    from datarefine.gui.tables import Tables

    app = QCoreApplication.instance() or QCoreApplication([])
    parent = QObject()
    t = Tables(parent, tmp_path)
    t.model.update(busy=True, view={"id": "old"})
    t.request("retail", {})
    assert t.pool.activeThreadCount() == 0
    t.cancel()
    with pytest.raises(InterruptedError):
        t.tick()
    t.finish({"busy": False, "status": "failed"})
    assert t.model["view"] == {"id": "old"}
    t.shutdown()
    t.finish({"view": {}})
    assert t.model["view"] and not t.watcher.files() and not t.timer.isActive()
    app.processEvents()


def test_privacy_and_chart_scope(tmp_path: Path) -> None:
    """No labels become identifiers and no protected measures enter the payload."""
    _, c, rows, _ = example(tmp_path)
    c["labels"][0] = 'input"; SELECT 1 --'
    c["columns"][1].update(additive=False, role="Excluded", currency="")
    report, table, _ = analyze(c, rows, c["columns"], False)
    assert report["columns"][0]["field"] == "c0"
    assert not any("500.000" in str(r) for r in table)
    assert "amount" not in chart(report, table, {})["labels"]
    assert report["estimatedRowBytes"] > 0


@pytest.mark.parametrize(
    ("data", "result"),
    [
        ("1\n2\n3\n", "Appended"),
        ("2\n", "Deleted"),
        ("2\n1\n", "Reordered"),
        ("4\n1\n", "Edited or replaced"),
    ],
)
def test_classification(tmp_path: Path, data: str, result: str) -> None:
    a = tmp_path / "a.csv"
    b = tmp_path / "b.csv"
    a.write_text("n\n1\n2\n")
    b.write_text("n\n" + data)
    assert lib.classify(a, b, dict(OPTIONS, delimiter=","), noop) == result
