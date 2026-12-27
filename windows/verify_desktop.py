"""Native packaging test with isolated preferences and a fixed local chart check."""
import json
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer
from PySide6.QtQuick import QQuickWindow

from datarefine.config import PROJECT_ROOT
from datarefine.gui import application as gui
from datarefine.gui.preferences import read_preferences
from datarefine.runtime import user_home


def verify() -> int:
    """Inspect the real packaged QML tree without changing saved user settings."""
    gui.QtWebEngineQuick.initialize()
    app = gui.QGuiApplication([])
    home = user_home()
    report = {"pages": [], "charts": {}, "passed": False}
    with tempfile.TemporaryDirectory(dir=home) as temp:
        prefs = Path(temp)
        engine = gui.create_window(PROJECT_ROOT, preferences_dir=prefs)
        if not engine.rootObjects():
            return 1
        window = engine.rootObjects()[0]
        if not isinstance(window, QQuickWindow):
            return 1

        def wait(predicate):
            deadline = time.monotonic() + 35
            while not predicate():
                if time.monotonic() > deadline:
                    raise TimeoutError
                yield 100

        def steps(engine=engine):
            yield from wait(lambda: not window.property("busy"))
            report["state"] = window.property("phase")
            report["online"] = bool(window.property("snapshot").get("online"))
            yield from wait(lambda: window.property("rendered"))
            panels = ["salesPlot", "dataset", "profilePage", "cleanPage",
                      "monitorPage", *(["businessPage"] * 4), "dbPanel", "reportsPanel",
                      "healthPage", "settings"]
            plots = {0: "salesPlot", 2: "profilePlot", 3: "cleanPlot",
                     **dict.fromkeys(range(5, 9), "businessPlot")}
            for index, panel in enumerate(panels):
                window.setProperty("page", index)
                yield 900
                obj = window.findChild(QObject, panel)
                if obj is None or not obj.property("visible"):
                    raise ValueError
                if index in plots:
                    def rendered(index=index):
                        plot = window.findChild(QObject, plots[index])
                        return plot and str(plot.property("title")).startswith(
                            ("Rendered", "Static", "Profile ")
                        )
                    yield from wait(rendered)
                    report["charts"][index] = window.findChild(
                        QObject, plots[index]
                    ).property("title")
                if window.grabWindow().isNull():
                    raise ValueError
                report["pages"].append(index)
            new = "Dark" if engine.desktop.current.theme != "Dark" else "Light"
            engine.desktop.setValue("theme", new)
            yield 300
            report["saved"] = read_preferences(prefs).theme == new
            report["passed"] = report["saved"] and report["online"]
            window.close()

        iterator = steps()

        def tick():
            try:
                QTimer.singleShot(next(iterator), tick)
            except StopIteration:
                return
            except (RuntimeError, ValueError, TypeError, OSError, AttributeError) as exc:
                report["error"] = type(exc).__name__
                window.close()

        QTimer.singleShot(50, tick)
        code = app.exec()
        del engine
        report["exit"] = code
        with tempfile.NamedTemporaryFile(
            dir=home, prefix="verification-", suffix=".json", mode="w", delete=False
        ) as stream:
            json.dump(report, stream)
        return code or int(not report["passed"])
