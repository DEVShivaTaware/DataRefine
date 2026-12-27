"""One explicit, session-scoped retail watcher and serialized publication worker."""

import re
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QFileSystemWatcher,
    QObject,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication

from datarefine.config import PROJECT_ROOT
from datarefine.gui.sync_bundle import verify
from datarefine.pipeline import PipelineLockError, pipeline_lock, utc_now
from datarefine.pipeline_publication import checked
from datarefine.sync_engine import Control, require
from datarefine.sync_source import stamp
from datarefine.sync_store import read_state, synchronize


class Live(QObject):
    """Filesystem notifications are hints. Publication is the only model change."""

    changed = Signal()
    phase = Signal(str)
    ready = Signal(object, object, object)

    def __init__(self, engine: QObject, home: Path) -> None:
        super().__init__(engine)
        self.engine = engine
        self.home = home
        self.source = home / "inbox/retail.csv"
        self.enabled = self.pending = self.busy = self.closed = False
        self.control = None
        self.lease = None
        self.detected = ""
        self.seen = None
        self.state = "Disabled"
        self.active = {}
        self.history = []
        self.strategy = ""
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self.hint)
        self.watcher.directoryChanged.connect(self.reconcile)
        self.poll = QTimer(self)
        self.poll.setInterval(3000)
        self.poll.timeout.connect(self.reconcile)
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.setInterval(850)
        self.delay.timeout.connect(self.dispatch)
        self.phase.connect(self.update, Qt.QueuedConnection)
        self.ready.connect(self.finish, Qt.QueuedConnection)
        QGuiApplication.instance().aboutToQuit.connect(self.shutdown)

    def acquire(self) -> None:
        """Prevent another window from reclaiming this session's readers."""
        if self.lease:
            require(self.home.resolve() == self.home)
            return
        require(
            self.home.parent == PROJECT_ROOT / "logs"
            and re.fullmatch("retail-sync|retail-demo-[a-f0-9]{8}", self.home.name)
        )
        checked(PROJECT_ROOT, "logs/" + self.home.name + "/inbox").mkdir(
            parents=True, exist_ok=True
        )
        lease = pipeline_lock(self.home)
        lease.__enter__()
        self.lease = lease

    @Slot()
    def startup(self) -> None:
        """Resume the committed pointer only. Never enable monitoring on launch."""
        if (self.home / "state.json").is_file():
            self.begin(True)

    @Property("QVariantMap", notify=changed)
    def data(self) -> dict:
        """Only identifiers and bounded status lines are exposed."""
        return {
            "detected": self.detected,
            "state": self.state,
            "enabled": self.enabled,
            "pending": self.pending,
            "busy": self.busy,
            "path": "logs/" + self.home.name + "/inbox/retail.csv",
            "strategy": self.strategy,
            "active": self.active.get("id", ""),
            "source": self.active.get("source", ""),
            "last": self.active.get("end", ""),
            "history": self.history,
        }

    def observe(self) -> tuple:
        """Treat unavailable files as a distinct persistent observation."""
        try:
            return stamp(self.source)
        except (OSError, ValueError):
            return ()

    @Slot()
    def reconcile(self) -> None:
        """Recover replacement saves and missed native events."""
        if not self.enabled:
            return
        observed = self.observe()
        if observed and str(self.source) not in self.watcher.files():
            self.watcher.addPath(str(self.source))
        if observed != self.seen:
            self.hint()

    @Slot()
    def hint(self) -> None:
        """Coalesce even when notifications race an active generation."""
        if not self.enabled:
            return
        self.seen = self.observe()
        self.detected = utc_now()[:19]
        if self.busy:
            self.pending = True
        else:
            self.state = "Change detected"
            self.delay.start()
        self.changed.emit()

    @Slot()
    def dispatch(self) -> None:
        """Refresh the latest observed version once."""
        if self.enabled:
            self.begin(False)

    @Slot(bool)
    def watch(self, on: bool) -> None:
        """Called only after confirmation. Disabling does not cancel a running job."""
        if self.enabled == on:
            return
        if on:
            try:
                self.acquire()
            except (OSError, ValueError, PipelineLockError):
                self.update("Workspace unavailable")
                return
            self.enabled = True
            self.watcher.addPath(str(self.source.parent))
            self.poll.start()
            self.seen = None
            self.reconcile()
        else:
            self.enabled = False
            self.delay.stop()
            self.poll.stop()
            self.pending = False
            paths = self.watcher.files() + self.watcher.directories()
            if paths:
                self.watcher.removePaths(paths)
            if not self.busy:
                self.state = "Disabled"
        self.changed.emit()

    @Slot()
    def now(self) -> None:
        """Explicit manual action independent of auto mode."""
        self.begin(False)

    def begin(self, recovery: bool) -> None:
        """Serialize with pipeline operations and block a request during export."""
        e = self.engine
        if self.closed or self.busy:
            return
        if (
            e.monitor.proc
            or e.monitor.sync
            or e.explorer.saving
            or any(p.writing for p in (e.cleaning, e.analytics))
            or any(x.current and x.current.op == "save" for x in (e.library, e.catalog))
        ):
            if self.enabled or recovery:
                if recovery:
                    QTimer.singleShot(900, self.startup)
                else:
                    self.delay.start()
            else:
                self.update("Busy • retry after export or pipeline work")
            return
        try:
            self.acquire()
        except (OSError, ValueError, PipelineLockError):
            self.update("Workspace unavailable")
            return
        self.delay.stop()
        self.control = Control()
        self.busy = True
        self.strategy = ""
        self.update("Reconciling startup" if recovery else "Waiting for stable source")
        self.pool.start(lambda: self.worker(recovery))

    def worker(self, recovery: bool) -> None:
        """Never publish an interrupted candidate, even if its SQL transaction committed."""
        result = {"outcome": "Recovery required"}
        bundle = None
        state = {}
        try:
            with pipeline_lock(PROJECT_ROOT):
                if recovery:
                    state = read_state(self.home)
                    active = state["active"]
                    if active:
                        bundle = verify(checked(self.home, active["id"]), active)
                    result = {
                        "outcome": "Recovery required"
                        if state["pending"]
                        else "Disabled"
                    }
                else:
                    result, bundle = synchronize(
                        self.home, self.control, self.phase.emit, verify
                    )
                    state = read_state(self.home)
        except PipelineLockError:
            result = {"outcome": "Pipeline locked • retry manually"}
        except Exception:  # noqa: BLE001 - never expose private driver messages
            result = {"outcome": "Recovery required"}
        self.ready.emit(result, bundle, state)

    @Slot(str)
    def update(self, text: str) -> None:
        """Keep stage activity separate from verified dashboard totals."""
        if self.closed:
            return
        if "Full refresh" in text:
            self.strategy = text
        if text.startswith("Processing • "):
            stage = text.split(" • ")[1]
            text = {
                "database_load": "Synchronizing PostgreSQL",
                "database_setup": "Starting isolated PostgreSQL",
                "analysis": "Regenerating analytics",
                "visualization": "Generating charts and findings",
                "final_verification": "Final pipeline verification",
            }.get(stage, text)
        if self.busy and self.control.stop.is_set():
            text = "Cancellation requested"
        self.state = text
        self.changed.emit()

    def install(self, bundle: dict, active: dict) -> None:
        """Replace roots and model generations together in one GUI event turn."""
        e = self.engine
        root = bundle["root"]
        controller = e.controller
        controller.version += 1
        controller.root = root
        controller.busy = False
        w = controller.window
        w.setProperty("busy", False)
        w.setProperty("phase", "Ready")
        w.setProperty("snapshot", bundle["overview"])
        for p, value in zip(controller.providers, bundle["providers"], strict=True):
            p.root = root
            p.token += 1
            p.busy = True
            p.publish(p.token, value, "")
        e.explorer.invalidate()
        e.explorer.root = root
        e.explorer.page = e.explorer.pending = None
        for desk in (e.library, e.catalog):
            desk.cancel()
            desk.current = desk.selection = desk.pending = None
            desk.root = root
            desk.state = bundle[desk.mode]
            desk.result.emit(desk.mode, {**desk.state, "elapsed": 0}, "")
        m = e.monitor
        m.root = root
        m.logs.clear()
        m.truncated = False
        m.reset("run")
        m.rows = [bundle["record"]]
        m.last = bundle["record"]["end"]
        m.decoder.run = bundle["record"]["id"]
        m.duration = bundle["run"]["duration_seconds"]
        m.ready = "Ready"
        m.state = "Completed"
        m.details = (
            "Verified monitored generation • "
            + root.name[:12]
            + " • Selection pages reset"
        )
        m.checks = []
        for item, stage in zip(m.stages, bundle["run"]["stages"], strict=True):
            item.update(
                state="Cached" if stage["status"] == "reused" else "Completed",
                seconds=stage["duration_seconds"],
            )
        m.changed.emit()
        self.active = active
        w.generationRefresh.emit()

    @Slot(object, object, object)
    def finish(self, result: dict, bundle: dict | None, state: dict) -> None:
        """A successful commit wins over late cancellation."""
        if self.closed:
            return
        if bundle and (result["outcome"] != "Unchanged" or not self.active):
            self.install(bundle, state["active"])
        self.busy = False
        self.control = None
        self.state = result["outcome"]
        if result.get("strategy"):
            self.strategy = result["change"] + " • " + result["strategy"]
        if state:
            self.history = []
            for row in state["history"][:20]:
                line = f"{row['end'][:19]} UTC   {row['change']}   {row['strategy']}   {row['outcome']}   {row['seconds']} s"
                if re.fullmatch(r"[a-zA-Z0-9 .:•_-]{1,175}", line):
                    self.history.append(line)
        if self.state == "Recovery required":
            self.watch(False)
            self.state = "Recovery required"
        if self.state == "Pipeline locked • retry manually" and self.enabled:
            self.delay.start()
        if self.pending and self.enabled:
            self.pending = False
            self.delay.start()
        self.changed.emit()

    @Slot()
    def cancel(self) -> None:
        """Cancel at a cooperative stage boundary."""
        if self.control:
            self.control.cancel()
            self.update("Cancellation requested")

    @Slot()
    def shutdown(self) -> None:
        """Release the workspace lease after all readers and writes have drained."""
        self.closed = True
        self.watch(False)
        self.cancel()
        self.pool.waitForDone()
        if self.lease:
            for provider in (
                self.engine.explorer,
                self.engine.catalog,
                self.engine.library,
                self.engine.controller,
                *self.engine.controller.providers,
            ):
                provider.pool.waitForDone()
            self.lease.__exit__(None, None, None)
            self.lease = None
