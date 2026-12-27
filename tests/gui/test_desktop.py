"""Desktop boundaries and an opt-in native QML smoke test."""

import subprocess
import sys
from pathlib import Path

import pytest

from datarefine import cli
from datarefine.config import PROJECT_ROOT
from datarefine.gui.reports import monthly


def test_missing_gui(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    """A CLI-only installation gives an actionable setup command."""
    monkeypatch.setitem(sys.modules, "datarefine.gui.application", None)
    assert cli.main(["gui"]) == 1
    assert ".[gui]" in capsys.readouterr().err


def test_snapshot(tmp_path: Path) -> None:
    """Only validated aggregates can cross the presentation boundary."""
    points = monthly(PROJECT_ROOT)
    assert all(len(point) == 3 for point in points)
    for name in ("charts/visualization_manifest.json", "analysis/analysis_summary.json",
                 "analysis/monthly_sales_performance.csv"):
        target = tmp_path / "reports" / name
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes((PROJECT_ROOT / "reports" / name).read_bytes())
    target.write_bytes(target.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="identity"):
        monthly(tmp_path)


def test_native_window(tmp_path: Path) -> None:
    """Exercise real rendering and empty state in a separate Qt process."""
    pytest.importorskip("PySide6")
    script = """
import sys
from pathlib import Path
from PySide6.QtCore import QTimer
from datarefine.gui.application import (
    QtWebEngineQuick, QGuiApplication, create_window, PROJECT_ROOT,
)
QtWebEngineQuick.initialize()
app = QGuiApplication([])
empty = create_window(Path(sys.argv[1]))
assert not empty.rootObjects()[0].property("payload")
engine = create_window(PROJECT_ROOT)
empty.rootObjects()[0].close()
window = engine.rootObjects()[0]
window.resize(860, 620)
ticks = []
def check():
    ticks.append(True)
    if window.property("rendered") and len(ticks) > 5:
        window.close()
timer = QTimer()
timer.timeout.connect(check)
timer.start(100)
QTimer.singleShot(20000, app.quit)
app.exec()
assert window.property("rendered") and not window.isVisible()
del window, engine, empty
"""
    subprocess.run([sys.executable, "-c", script, str(tmp_path)], check=True, timeout=60)
