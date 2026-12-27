"""Test real Qt process delivery with fixed events and no production actions."""

import json
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

import pytest

from datarefine import pipeline_events as events


@pytest.mark.parametrize(
    "mode", ["status", "blocked", "invalid", "truncated", "locked", "failed", "cancel"]
)
def test_monitor_process(tmp_path: Path, mode: str, monkeypatch, capsys) -> None:
    """A child cannot report success by exit code alone or leak unknown messages."""
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, QTimer

    from datarefine.gui import monitor

    app = QCoreApplication.instance() or QCoreApplication([])
    parent = QObject()
    root = tmp_path.resolve()
    package = root / "src/datarefine"
    package.mkdir(parents=True)
    (package / "__init__.py").touch()
    monkeypatch.setattr(monitor, "PROJECT_ROOT", root)
    monkeypatch.setattr(
        events.engine, "load_settings", lambda: SimpleNamespace(project_root=root)
    )
    monkeypatch.setattr(events, "history", lambda _: [])

    def doctor():
        if mode == "failed":
            raise ValueError("PRIVATE_SENTINEL")
        if mode == "locked":
            raise events.engine.PipelineLockError()
        return [
            {"name": name, "status": "passed"}
            for name in events.CHECKS
            if name != "Execution lock"
        ]

    monkeypatch.setattr(events.engine, "doctor", doctor)
    stages = [{"stage": s, "action": "reuse"} for s in events.KEYS]
    if mode == "blocked":
        stages[-1]["action"] = "blocked"
    monkeypatch.setattr(events.engine, "status", lambda: {"stages": stages})
    code = events.execute(Namespace(command="status"))
    frames = capsys.readouterr().out
    assert "PRIVATE_SENTINEL" not in frames
    assert json.loads(frames.splitlines()[0])["state"] == "status"
    if mode == "invalid":
        frames = "PRIVATE_SENTINEL" * 2000 + "\n"
    if mode == "truncated":
        frames = frames[:-5]
    child = f"import sys\nsys.stdout.write({frames!r})\nsys.exit({code})\n"
    if mode == "cancel":
        child = "import sys\nassert sys.stdin.buffer.read(1)==b'C'\nprint('PRIVATE_SENTINEL')\n"
    (package / "__main__.py").write_text(child)
    m = monitor.Monitor(parent, root)
    m.request("status;ignored")
    assert m.proc is None
    m.request("run" if mode == "cancel" else "status")
    first = m.proc
    m.request("doctor")
    assert first is m.proc and m.data["busy"]
    if mode == "cancel":
        m.cancel()
        assert m.pending
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(12000)
    m.changed.connect(lambda: loop.quit() if not m.proc else None)
    loop.exec()
    timer.stop()
    assert not m.data["busy"] and "PRIVATE_SENTINEL" not in str(m.data)
    if mode == "status":
        assert m.state == "Status checked" and m.ready == "Ready"
        assert len(m.checks) == len(events.CHECKS)
    elif mode == "blocked":
        assert m.ready == "Review" and "blocked" in m.details
    elif mode in ("invalid", "truncated", "cancel"):
        assert m.state == "Invalid event stream" and m.ready == "Unavailable"
    else:
        assert m.ready == "Unavailable" and m.code == "1"
    for _ in range(190):
        m.log("2026-01-01T00:00:00", "Pipeline", "Bounded")
    assert len(m.data["logs"]) == 160 and m.truncated
    m.shutdown()
    app.processEvents()
