"""Qt Quick bootstrap and read-only overview controller."""

import json
import sys
from pathlib import Path
from time import perf_counter
from urllib.parse import quote

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWebEngineQuick import QtWebEngineQuick

from datarefine.config import PROJECT_ROOT, load_database_settings
from datarefine.database.connection import check_connection
from datarefine.generation import analyst_for
from datarefine.gui.business_controller import Analytics
from datarefine.gui.clean_controller import Cleaning
from datarefine.gui.desk import Desk
from datarefine.gui.explorer import Explorer
from datarefine.gui.health import Health
from datarefine.gui.live import Live
from datarefine.gui.monitor import Monitor
from datarefine.gui.preferences import Desktop
from datarefine.gui.profile_controller import Profiles
from datarefine.gui.reports import _read
from datarefine.gui.snapshot import Stale, snapshot
from datarefine.gui.tables import Tables
from datarefine.pipeline import pipeline_lock
from datarefine.runtime import FROZEN, user_home

BASE = Path(__file__).parent


class Reader(QRunnable):
    """Keep disk and PostgreSQL work off the render thread."""

    def __init__(self, owner: "Controller", publication: tuple = ()) -> None:
        super().__init__()
        self.owner = owner
        self.publication = publication
        self.version = owner.version

    def run(self) -> None:
        """Deliver fixed error states without report or driver messages."""
        started = perf_counter()
        data = {}
        try:
            root = self.owner.root
            if self.publication:
                with pipeline_lock(root):
                    raw = _read(root, "pipeline/pipeline_run_summary.json")
                    report = json.loads(raw)
                    if (
                        report["pipeline_run_id"],
                        report["source_sha256"],
                    ) != self.publication:
                        raise Stale
                    data = snapshot(root)
                    bundle = [p.read_snapshot() for p in self.owner.providers]
                    if _read(root, "pipeline/pipeline_run_summary.json") != raw:
                        raise Stale
                    data["_bundle"] = bundle
            else:
                data = snapshot(root)
            data["payload"] = quote(json.dumps(data.pop("months")), safe="")
            state = "Ready"
        except FileNotFoundError:
            state = "Missing reports"
        except Stale:
            state = "Stale reports"
        except Exception:  # noqa: BLE001 - sanitize all damaged report errors
            state = "Validation error"
        data["loadMs"] = round(1000 * (perf_counter() - started))
        if state == "Ready":
            try:
                check_connection(analyst_for(root,load_database_settings()), "analyst")
                data["online"] = True
            except Exception:  # noqa: BLE001 - offline reports remain usable
                data["online"] = False
        self.owner.finished.emit(self.version, state, data)


class Controller(QObject):
    """Serialize refresh requests and publish snapshots on the UI thread."""

    finished = Signal(int, str, object)

    def __init__(self, engine: QQmlApplicationEngine, root: Path) -> None:
        super().__init__(engine)
        self.root = root
        self.version = 0
        self.monitor = engine.monitor
        self.providers = (engine.profiles, engine.cleaning, engine.analytics)
        self.monitor.published.connect(self.reload)
        self.pool = QThreadPool(self)
        self.window = engine.rootObjects()[0]
        self.window.refreshRequested.connect(self.refresh)
        self.finished.connect(self.publish, Qt.ConnectionType.QueuedConnection)
        self.busy = False
        QGuiApplication.instance().aboutToQuit.connect(self.pool.waitForDone)
        self.refresh()

    @Slot()
    def refresh(self) -> None:
        """Ignore overlapping requests."""
        if not self.busy:
            self.busy = True
            self.window.setProperty("busy", True)
            self.pool.start(Reader(self))

    @Slot(str, str)
    def reload(self, run: str, source: str) -> None:
        """Invalidate stale deliveries and prepare a single verified generation."""
        self.version += 1
        self.busy = True
        self.window.setProperty("busy", True)
        for p in self.providers:
            p.token += 1
            p.busy = True
        self.pool.start(Reader(self, (run, source)))

    @Slot(int, str, object)
    def publish(self, version: int, state: str, data: dict) -> None:
        """Replace the view atomically after validation."""
        if version != self.version:
            return
        if self.monitor.sync:
            self.monitor.sync = False
            if state != "Ready":
                for p in self.providers:
                    p.busy = False
                self.busy = False
                self.window.setProperty("busy", False)
                self.window.refreshFailed.emit()
                self.monitor.details = "Dashboard validation failed. Earlier results retained. Inspect status."
                self.monitor.ready = "Review"
                self.monitor.changed.emit()
                return
            for provider, value in zip(
                self.providers, data.pop("_bundle"), strict=True
            ):
                provider.publish(provider.token, value, "")
            self.window.verifiedRefresh.emit()
            self.monitor.details = (
                "Verified dashboards refreshed. Explorer reload requested."
            )
            self.monitor.ready = "Ready"
            self.monitor.changed.emit()
        self.window.setProperty("phase", state)
        self.window.setProperty("snapshot", data)
        self.busy = False
        self.window.setProperty("busy", False)


def create_window(root: Path, sync_home: Path | None = None, preferences_dir: Path | None = None) -> QQmlApplicationEngine:
    """Start loading after the shell has been created."""
    engine = QQmlApplicationEngine()
    engine.tables = Tables(engine, root / 'logs/table-library')
    engine.rootContext().setContextProperty('tables', engine.tables)
    engine.catalog = Desk(engine, root, "db")
    engine.library = Desk(engine, root, "books")
    engine.rootContext().setContextProperty("dbDesk", engine.catalog)
    engine.rootContext().setContextProperty("bookDesk", engine.library)
    engine.monitor = Monitor(engine, root)
    engine.live = Live(engine,sync_home or root/"logs/retail-sync")
    engine.rootContext().setContextProperty("liveSync", engine.live)
    engine.rootContext().setContextProperty("monitor", engine.monitor)
    engine.analytics = Analytics(engine, root)
    engine.rootContext().setContextProperty("analytics", engine.analytics)
    engine.cleaning = Cleaning(engine, root)
    engine.rootContext().setContextProperty("cleaning", engine.cleaning)
    engine.profiles = Profiles(engine, root)
    engine.rootContext().setContextProperty("profiles", engine.profiles)
    engine.explorer = Explorer(engine, root)
    engine.rootContext().setContextProperty("explorer", engine.explorer)
    engine.desktop = Desktop(engine, preferences_dir)
    engine.health = Health(engine)
    engine.rootContext().setContextProperty("desktopPrefs", engine.desktop)
    engine.rootContext().setContextProperty("health", engine.health)
    url = QUrl.fromLocalFile(str(BASE / "resources/charts/index.html"))
    engine.setInitialProperties({"plotUrl": url.toString()})
    engine.load(QUrl.fromLocalFile(str(BASE / "qml/Main.qml")))
    if engine.rootObjects():
        engine.controller = Controller(engine, root)
        engine.desktop.initialize(engine.rootObjects()[0])
        if root==PROJECT_ROOT:engine.live.startup()
    return engine


def launch() -> int:
    """Initialize Chromium before the native event loop and release QML first."""
    QtWebEngineQuick.initialize()
    app = QGuiApplication([sys.argv[0]])
    app.setApplicationName("DataRefine")
    if FROZEN:
        from PySide6.QtGui import QIcon

        app.setWindowIcon(QIcon(str(BASE / "resources/DataRefine.ico")))
    prefs = (user_home() if FROZEN else PROJECT_ROOT / "logs") / "preferences"
    engine = create_window(PROJECT_ROOT, preferences_dir=prefs)
    if not engine.rootObjects():
        print(
            "Desktop resources unavailable. Reinstall the gui extra.", file=sys.stderr
        )
        return 1
    result = app.exec()
    del engine
    return result
