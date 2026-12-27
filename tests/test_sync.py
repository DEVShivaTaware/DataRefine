"""Isolated synchronization tests. No Docker resources or production writes."""

import csv
import os
from pathlib import Path

import pytest

from datarefine import sync_store as store
from datarefine.sync_engine import Control, resource
from datarefine.sync_source import Unstable, Unsupported, capture, compare, plan, stamp
from datarefine.validation import EXPECTED_COLUMNS

A = ["INV", "CODE", "Quoted, item\nline", "3", "2010-01-12 11:30:00", "1.250", "", "UK"]
B = ["INV", "CODE", "Other", "1", "2010-01-13 11:30:00", "0", "", "UK"]
C = ["CINV", "CODE", "Return", "-1", "2010-01-14 11:30:00", "1.250", "", "UK"]


def write(path: Path, rows: list, ending: str = "\r\n") -> Path:
    """Write genuine multiline CSV records."""
    with path.open("w", newline="", encoding="utf8") as f:
        csv.writer(f, lineterminator=ending).writerows([EXPECTED_COLUMNS, *rows])
    return path


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([A, B], "Encoding or configuration"),
        ([A, B, A], "Append only"),
        ([A, B, C], "Append only"),
        ([A, B, B, C], "Append only"),
        ([A, B, [*A[:3], "9999", *A[4:]]], "Append only"),
        ([A, B, [*A[:2], "", *A[3:]]], "Append only"),
        ([A], "Deleted records"),
        ([B, A], "Reordered"),
        ([C], "Complete replacement"),
        ([A, C, C], "Mixed changes"),
        ([[*A[:3], "7", *A[4:]], B], "Modified or substituted records"),
        ([[*A[:5], "2.000", *A[6:]], B], "Modified or substituted records"),
        ([[*A[:2], "Modified", *A[3:]], B], "Modified or substituted records"),
    ],
)
def test_change(tmp_path: Path, rows: list, expected: str) -> None:
    """Preserve order and multiplicity without guessing an invoice key."""
    result = compare(
        write(tmp_path / "old.csv", [A, B]),
        write(tmp_path / "new.csv", rows, "\n"),
        lambda: None,
    )
    assert result["change"] == expected and result["rows"] == len(rows)
    assert plan(False, True)[0] == "Full refresh"
    if expected == "Append only":
        assert result["added"] == len(rows) - 2


def test_plan() -> None:
    """Only a proven identity match permits reuse."""
    assert plan(True, True)[0] == "No operation"
    assert plan(True, False)[0] == "Full refresh"
    with pytest.raises(ValueError):
        resource("../../datarefine")


@pytest.fixture
def inbox(tmp_path: Path) -> Path:
    """Fixed approved filename under an independent temporary directory."""
    path = tmp_path / "inbox"
    path.mkdir()
    return write(path / "retail.csv", [A, B])


def test_snapshot(inbox: Path, tmp_path: Path) -> None:
    target = tmp_path / "capture.csv"
    data = capture(inbox, target, 4096, lambda: None, lambda _: None, 0)
    old = stamp(inbox)
    write(tmp_path / "other", [C]).replace(inbox)
    assert stamp(inbox) != old
    assert store.sha256_file(target) == data["source"] != store.sha256_file(inbox)


@pytest.mark.parametrize(
    "problem", ["schema", "short", "locked", "oversize", "replace", "bad price"]
)
def test_rejected_capture(
    inbox: Path, tmp_path: Path, problem: str, monkeypatch
) -> None:
    target = tmp_path / "snapshot.csv"
    if problem == "schema":
        inbox.write_bytes(b"Wrong\n")
        with pytest.raises(Unsupported):
            compare(None, inbox, lambda: None)
        return
    if problem == "bad price":
        write(inbox, [[*A[:5], "NaN", *A[6:]]])
        with pytest.raises(ValueError):
            compare(None, inbox, lambda: None)
        return
    if problem == "short":
        inbox.write_bytes(inbox.read_bytes()[:-2])
    if problem == "locked":
        monkeypatch.setattr(
            Path, "open", lambda *_args, **_kw: (_ for _ in ()).throw(PermissionError())
        )

    def notify(state: str) -> None:
        if problem == "replace" and state == "Capturing snapshot":
            write(tmp_path / "replacement", [B]).replace(inbox)

    with pytest.raises((Unstable, ValueError, PermissionError)):
        capture(
            inbox,
            target,
            10 if problem == "oversize" else 4096,
            lambda: None,
            notify,
            0,
        )


def entry(char: str) -> dict:
    """Synthetic pointer with no report or customer fields."""
    return {
        "seconds": 1.0,
        "end": "2026-12-21T00:00:00+00:00",
        "outcome": "Updated",
        "strategy": "Full refresh",
        "change": "Initial snapshot",
        "id": char * 32,
        "source": char * 64,
        "manifest": char * 64,
        "config": char * 64,
    }


def test_commit_and_restart(tmp_path: Path, monkeypatch) -> None:
    """An interrupted rename keeps the single old pointer and pending candidate."""
    state = store.read_state(tmp_path)
    state.update(active=entry("a"), previous=entry("b"), pending="c" * 32)
    store.write_state(tmp_path, state)
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", lambda *_: (_ for _ in ()).throw(OSError()))
        with pytest.raises(OSError):
            store.publish(tmp_path, state, entry("c"))
    assert store.read_state(tmp_path) == state
    store.publish(tmp_path, state, entry("c"))
    latest = store.read_state(tmp_path)
    assert latest["active"] == entry("c") and latest["previous"] == entry("a")
    assert latest["retired"] == "b" * 32 and not latest["pending"]
    with pytest.raises(ValueError):
        store.dispose(tmp_path, "c" * 32)


@pytest.mark.parametrize(
    "boundary",
    [
        "capture",
        "profile",
        "database unavailable",
        "precommit",
        "postcommit",
        "analysis",
        "verification",
        "cancel",
    ],
)
def test_failed_candidate(
    inbox: Path, tmp_path: Path, monkeypatch, boundary: str
) -> None:
    """Synthetic boundary exceptions cannot activate incomplete evidence."""
    state = store.read_state(tmp_path)
    current = entry("a")
    old = tmp_path / current["id"] / "data/raw"
    old.mkdir(parents=True)
    current["source"] = store.sha256_file(write(old / store.CSV_NAME, [B]))
    state["active"] = current
    store.write_state(tmp_path, state)
    (tmp_path / "workspace.key").write_text("e" * 64)
    (old.parents[1] / ".env").write_text("CUSTOMER_HMAC_KEY=" + "e" * 64)
    monkeypatch.setattr(store, "dispose", lambda *_: None)

    def fail(*_args):
        raise RuntimeError("synthetic private detail")

    monkeypatch.setattr(
        store,
        "capture",
        fail if boundary == "capture" else lambda *_: {"source": "c" * 64},
    )

    def create(folder, *_args):
        if boundary == "database unavailable":
            fail()
        write(folder / "capture.csv", [A, B])

    monkeypatch.setattr(store, "provision", lambda *_: None)
    monkeypatch.setattr(
        store, "compare", lambda *_: {"change": "Append only", "rows": 2}
    )

    def execute(self, folder, *_args):
        create(folder)
        if boundary == "cancel":
            raise InterruptedError
        if boundary != "verification":
            fail()
        path = folder / "reports/pipeline/pipeline_run_summary.json"
        path.parent.mkdir(parents=True)
        path.write_text("{}")

    monkeypatch.setattr(Control, "execute", execute)
    item, bundle = store.synchronize(tmp_path, Control(), lambda _: None, fail)
    assert bundle is None and item["outcome"] != "Updated"
    assert store.read_state(tmp_path)["active"] == current
    assert "private detail" not in (tmp_path / "state.json").read_text()


@pytest.mark.skipif(os.name != "nt", reason="Windows mandatory byte lock")
def test_windows_lock(inbox: Path, tmp_path: Path) -> None:
    """A different handle must not read through a writer's mandatory lock."""
    import msvcrt

    with inbox.open("rb+") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            with pytest.raises(OSError):
                capture(inbox, tmp_path / "new", 4096, lambda: None, lambda _: None, 0)
        finally:
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def test_native_watcher(tmp_path: Path, monkeypatch) -> None:
    """Exercise the real Qt watcher without dispatching a pipeline."""
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QCoreApplication, QObject

    from datarefine.gui import live

    app = QCoreApplication.instance() or QCoreApplication([])
    monkeypatch.setattr(live, "PROJECT_ROOT", tmp_path)
    owner = QObject()
    service = live.Live(owner, tmp_path / "logs/retail-demo-12345678")
    service.watch(True)
    try:
        assert service.poll.isActive() and service.delay.isActive()
        for i in range(4):
            write(tmp_path / "replacement", [A] * (i + 1)).replace(service.source)
            service.reconcile()
            assert service.seen == stamp(service.source)
        assert service.delay.isSingleShot() and len(service.watcher.files()) == 1
        service.delay.stop()
        service.busy = True
        for _ in range(10):
            service.hint()
            service.now()
        assert service.pending and not service.delay.isActive()
        service.finish({"outcome": "Cancelled"}, None, {})
        assert service.delay.isActive() and not service.pending
        service.watch(False)
        assert not service.watcher.files() and not service.watcher.directories()
        assert not service.poll.isActive() and not service.delay.isActive()
        app.processEvents()
    finally:
        if service.lease:
            service.lease.__exit__(None, None, None)
            service.lease = None
        service.shutdown()
    assert service.pool.activeThreadCount() == 0


def test_retirement_refuses_unmarked_tree(tmp_path: Path, monkeypatch) -> None:
    """A journal alone must never authorize removing a directory."""
    monkeypatch.setattr(store, "PROJECT_ROOT", tmp_path)
    home = tmp_path / "logs/retail-demo-12345678"
    key = "b" * 32
    folder = home / key
    folder.mkdir(parents=True)
    state = store.read_state(home)
    state.update(active=entry("a"), retired=key)
    store.write_state(home, state)
    (folder / "candidate").write_text("incorrect")
    with pytest.raises(ValueError):
        store.dispose(home, key)
    assert folder.is_dir() and store.read_state(home) == state
    (folder / "candidate").write_text(key)
    store.dispose(home, key)
    store.dispose(home, key)
    assert not folder.exists() and store.read_state(home)["active"] == entry("a")


def test_delivery_only_after_publication(tmp_path: Path) -> None:
    """A failed refresh leaves prior providers intact. Success rotates all readers."""
    pytest.importorskip("PySide6")
    from unittest.mock import Mock

    from PySide6.QtCore import QCoreApplication, QObject

    from datarefine.gui.live import Live

    app = QCoreApplication.instance() or QCoreApplication([])
    engine = QObject()
    service = Live(engine, tmp_path)
    engine.controller = Mock(version=4, providers=[Mock(token=2) for _ in range(3)])
    engine.catalog = Mock(mode="db")
    engine.library = Mock(mode="books")
    engine.explorer = Mock()
    engine.monitor = Mock(stages=[])
    active = entry("a")
    state = {"active": active, "history": [active]}
    bundle = {
        "root": tmp_path / active["id"],
        "overview": {"values": ["1"]},
        "providers": ("profile", "clean", "charts"),
        "db": {"load": "new"},
        "books": {"version": "new"},
        "record": {"end": active["end"], "id": "new"},
        "run": {"duration_seconds": 1, "stages": []},
    }
    service.finish({"outcome": "Cancelled"}, None, {})
    engine.controller.window.generationRefresh.emit.assert_not_called()
    service.finish(active, bundle, state)
    assert app and service.active == active
    for provider, name in zip(
        engine.controller.providers, bundle["providers"], strict=True
    ):
        provider.publish.assert_called_once_with(3, name, "")
        assert provider.root == bundle["root"]
    for desk in (engine.catalog, engine.library):
        assert desk.root == bundle["root"] and desk.current is None
        desk.result.emit.assert_called_once()
    assert engine.explorer.root == bundle["root"] and engine.explorer.page is None
    service.finish({"outcome": "Unchanged"}, bundle, state)
    engine.controller.window.generationRefresh.emit.assert_called_once()
    service.shutdown()
