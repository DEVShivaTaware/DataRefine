"""Native monitor regression in a separate process with a private project root."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from datarefine.config import PROJECT_ROOT


def test_native_monitor(tmp_path: Path) -> None:
    """Exercise startup, exclusion, log bounds, shutdown and stale results."""
    pytest.importorskip("PySide6")
    shutil.copytree(
        PROJECT_ROOT / "src",
        tmp_path / "src",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    for folder in ("quality", "analysis", "charts", "pipeline"):
        dest = tmp_path / "reports" / folder
        dest.mkdir(parents=True)
        for item in (PROJECT_ROOT / "reports" / folder).iterdir():
            if item.suffix in {".md", ".json", ".csv"} and item.is_file():
                shutil.copyfile(item, dest / item.name)
    code = """
import sys,time
from pathlib import Path
from PySide6.QtCore import QObject,QProcess
from PySide6.QtQuick import QQuickWindow
from datarefine.gui import application as gui
from datarefine.pipeline import pipeline_lock
from datarefine.pipeline_events import KEYS
root=Path.cwd()
assert root==gui.PROJECT_ROOT
gui.QtWebEngineQuick.initialize()
app=gui.QGuiApplication([])
engine=gui.create_window(root)
w=engine.rootObjects()[0]
assert isinstance(w,QQuickWindow)
m=engine.monitor
def wait(predicate):
    start=time.monotonic()
    while not predicate():
        app.processEvents()
        time.sleep(.01)
        assert time.monotonic()-start<40
wait(lambda: not engine.controller.busy)
w.setProperty('reduced',True)
w.resize(740,550)
with pipeline_lock(root):
    w.setProperty("page",4)
    wait(lambda:m.proc is not None)
    p=m.proc
    assert p.arguments()==["-P","-s","-u","-m","datarefine","status","--events"]
    assert p.program()==sys.executable and p.workingDirectory()==str(root)
    m.request('run')
    assert p is m.proc
    wait(lambda:m.proc is None)
    assert m.state=='Execution lock unavailable'
    page=w.findChild(QObject,"monitorPage")
    assert page.property('compact') and w.property("reduced")
assert [row["key"] for row in m.data["stages"]]==list(KEYS)
m.request("run --force")
assert not m.proc
for i in range(500):
    m.log("2026-01-01T00:00:00","Pipeline",str(i))
assert m.truncated and len(m.logs)==160 and m.logs[0]['line'].endswith("340")
engine.controller.publish(-1,"Ready",{"payload":"stale"})
assert w.property("payload") and w.property("payload")!="stale"
import json
report=json.loads((root/"reports/pipeline/pipeline_run_summary.json").read_bytes())
m.sync=True
m.published.emit(report["pipeline_run_id"],report["source_sha256"])
wait(lambda:not m.sync)
old=engine.analytics.current
assert old is not None and engine.cleaning.records
m.sync=True
m.published.emit("f"*32, report["source_sha256"])
wait(lambda:not m.sync)
assert w.property("staleDashboards") and engine.analytics.current is old
m.proc=QProcess(m)
m.finish(2,QProcess.CrashExit)
assert m.state=="Unexpected termination"
original=sys.executable
sys.executable=str(root/"missing.exe")
m.request("doctor")
wait(lambda:not m.proc)
assert m.state=="Startup failed"
sys.executable=original
with pipeline_lock(root):
    m.request("status")
    w.close()
    assert w.isVisible()
    wait(lambda:not w.isVisible())
    assert not m.proc
del page,p,m,w,engine
"""
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("DB_", "POSTGRES_", "DATAREFINE_", "CUSTOMER_HMAC"))
    }
    env["PYTHONPATH"] = str(tmp_path / "src")
    subprocess.run(
        [sys.executable, "-P", "-c", code],
        env=env,
        cwd=tmp_path,
        check=True,
        timeout=100,
    )
