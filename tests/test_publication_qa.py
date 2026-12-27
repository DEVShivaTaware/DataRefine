"""Exercise publication identity, isolated dataset switching and worker lifetimes."""

import hashlib
import json
import os
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from datarefine import profiling_bins as bins
from datarefine.tabular import library, storage


def test_distribution_publication(tmp_path: Path, monkeypatch) -> None:
    """A distribution supplement is tied to the reviewed input and whiskers."""
    raw = tmp_path / "data/raw"
    quality = tmp_path / "reports/quality"
    run = tmp_path / "reports/pipeline"
    for p in (raw, quality, run):
        p.mkdir(parents=True)
    f = raw / "online_retail_ii.csv"
    f.write_text(
        "Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country\n"
        + "".join(f"A1,B,Widget,{n},2026-01-01,{n},private,UK\n" for n in [-4, 1, 2, 6])
    )
    stats = {
        "minimum": -4,
        "maximum": 6,
        "iqr_lower_fence": 0,
        "iqr_upper_fence": 3,
        "lower_whisker": 1,
        "upper_whisker": 2,
        "iqr_outlier_count": 2,
    }
    profile = quality / "quality_profile.json"
    label = "reports/quality/quality_profile.json"
    digest = bins.sha256_file(f)

    def evidence():
        profile.write_text(
            json.dumps(
                {
                    "row_count": 4,
                    "source_sha256": digest,
                    "extended": {
                        "numeric_descriptive": {"Price": stats, "Quantity": stats}
                    },
                }
            )
        )
        (run / "pipeline_run_summary.json").write_text(
            json.dumps(
                {
                    "status": "completed",
                    "source_sha256": digest,
                    "input_record_count": 4,
                    "stages": [
                        {"output_artifacts": {label: bins.sha256_file(profile)}}
                    ],
                }
            )
        )

    evidence()
    monkeypatch.setattr(
        bins,
        "load_settings",
        lambda: SimpleNamespace(
            project_root=tmp_path, raw_dir=raw, max_input_file_size_bytes=10240
        ),
    )
    monkeypatch.setattr(bins, "CHUNK_ROWS", 2)
    target = bins.generate()
    original = target.read_bytes()
    report = json.loads(original)
    assert b"private" not in original
    assert (
        report["sha256"]
        == hashlib.sha256(
            json.dumps(report["data"], sort_keys=True).encode()
        ).hexdigest()
    )
    for result in report["data"]["bins"].values():
        assert sum(result["central"]["counts"]) == 2
        assert sum(result["linear"]["counts"]) == 4
        assert result["below"] == result["above"] == 1
    stats["upper_whisker"] = 3
    evidence()
    with pytest.raises(bins.ProfileError, match="Histogram mismatch"):
        bins.generate()
    f.write_bytes(f.read_bytes().replace(b"Widget", b"Gadget"))
    with pytest.raises(bins.ProfileError, match="Unverified source"):
        bins.generate()
    assert target.read_bytes() == original


@pytest.mark.skipif(
    os.getenv("DATAREFINE_TEST_TABLES") != "1", reason="isolated PostgreSQL required"
)
def test_library_switch_and_recovery(tmp_path: Path) -> None:
    """Load two disposable datasets and check real journal, query and cleanup paths."""
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, QTimer, QUrl

    from datarefine.gui.tables import Tables

    app = QCoreApplication.instance() or QCoreApplication([])
    parent = QObject()
    root = tmp_path / "managed"
    t = Tables(parent, root)

    def request(op, **args):
        t.request(op, args)
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)

        def finish():
            if not t.model["busy"]:
                loop.quit()

        t.changed.connect(finish)
        timer.start(75000)
        if t.model["busy"]:
            loop.exec()
        t.changed.disconnect(finish)
        timer.stop()
        assert not t.model["busy"]
        return t.model["view"]

    def make(path: str, marker: str) -> dict:
        f = tmp_path / path
        f.write_text(
            f"Zone,email,Measure\n{marker},canary@example.invalid,10\nNorth,canary@example.invalid,11\n"
        )
        request("preview", url=QUrl.fromLocalFile(str(f)).toString(), options={})
        assert t.model["step"] == "schema"
        columns = deepcopy(t.model["preview"]["columns"])
        assert columns[1]["role"] == "Sensitive"
        columns[0].update(role="Category", kind="Category")
        request("review", columns=deepcopy(columns), drop=False)
        assert t.model["step"] == "review"
        request("edit")
        request("review", columns=columns, drop=False)
        request("commit", name=marker, approved=False)
        assert not t.model["view"]
        view = request("commit", name=marker, approved=True)
        assert view["rows"] == 2 and "canary" not in str(view)
        return view

    try:
        request("library")
        a = make("first.csv", "IsolatedWest")
        request("library")
        b = make("second.csv", "IsolatedEast")
        assert a["id"] != b["id"]
        for op, row, other in (("open", a, b), ("resume", b, a)):
            request("library")
            view = request(op, id=row["id"])
            assert view["id"] == row["id"]
            request("query", index=0, mode="Rows", last=0)
            assert row["name"] in str(t.model["query"]) and other["name"] not in str(
                (t.model["view"], t.model["query"])
            )
            assert "canary" not in str(t.model["query"])
            for mode in ("chart", "save"):
                result = request(
                    mode,
                    mode="Frequency",
                    x=0,
                    y=1,
                    group="Month",
                    agg="Count",
                    filter="",
                )
                assert row["name"] in str(result["chart"])
        f = tmp_path / "second.csv"
        data = f.read_bytes()
        f.write_bytes(data.replace(b"Zone", b"Other"))
        assert request("refresh")["active"] == b["active"]
        assert "drift" in t.model["status"]
        for i in (12, 13):
            f.write_bytes(data + f"Central,,{i}\n".encode())
            v = request("refresh")
            assert v["active"] != b["active"] and v["rows"] == 3
        home = t.home(b["id"])
        s = library.state(home)
        assert s["retired"] == b["active"]
        request("cleanup", id=b["id"], generation=s["previous"], approved=True)
        assert library.state(home) == s
        request("cleanup", id=b["id"], generation=s["retired"], approved=True)
        assert not library.state(home)["retired"] and (home / s["previous"]).exists()
        t.watch(True)
        assert t.timer.isActive()
        t.hint()
        t.watch(False)
        assert not t.watcher.files() and not t.timer.isActive()
        request("library")
        request("rename", id=b["id"], name="Archived table")
        request("archive", id=b["id"])
        request("remove", id=b["id"], approved=False)
        assert home.is_dir()
        request("remove", id=b["id"], approved=True)
        assert not home.exists() and f.read_bytes().startswith(data)
        request("retail")
        assert not t.model["view"] and not t.model["query"]
    finally:
        t.shutdown()
        app.processEvents()
        for folder in root.iterdir():
            if len(folder.name) == 32:
                storage.remove(folder)
