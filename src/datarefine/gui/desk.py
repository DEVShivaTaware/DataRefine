"""Serialized native explorer operations and generation-safe publication."""

from pathlib import Path
from threading import Event, Lock
from time import perf_counter

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication

from datarefine.gui.catalog import inspect_db
from datarefine.gui.library import csv_data, inventory, open_report, write_file
from datarefine.gui.page_export import destination


class Work(QRunnable):
    """Capture inputs and keep a cancellation handle only while executing."""

    def __init__(self, desk: "Desk", op: str, args: dict):
        super().__init__()
        self.desk, self.op, self.args = desk, op, args
        self.root = desk.root
        self.stop = Event()
        self.conn = None
        self.lock = Lock()

    def attach(self, conn) -> None:
        """Register the connection without passing it through Qt."""
        with self.lock:
            if self.stop.is_set():
                raise InterruptedError
            self.conn = conn

    def interrupt(self) -> None:
        """Dispatch libpq cancellation off the UI thread."""
        with self.lock:
            if self.conn and not self.conn.closed:
                try:
                    self.conn.cancel()
                except Exception:  # noqa: BLE001 - closed or disconnected, timeout remains
                    return

    def run(self) -> None:
        """Return only sanitized outcomes."""
        start = perf_counter()
        data = {}
        error = ""
        try:
            if self.stop.is_set():
                raise InterruptedError
            if self.op == "books":
                data = inventory(self.root)
            elif self.op == "open":
                data = open_report(self.root, **self.args)
            elif self.op == "save":
                path, expected, selection, ext = self.args["target"]
                raw = (
                    open_report(self.root, **selection, export=True)
                    if "item" in selection
                    else csv_data(selection["headers"], selection["rows"])
                )
                write_file(path, expected, raw, self.stop, ext)
            else:
                data = inspect_db(self.root, self.op, self.args, self.attach)
            data["elapsed"] = round((perf_counter() - start) * 1000)
        except Exception:  # noqa: BLE001 - never forward driver or file errors
            error = (
                "Database unavailable or incompatible"
                if self.op == "db"
                else "Request failed • check connection, time limit and load identity"
                if self.op in ("rows", "sql")
                else "Operation blocked • check report integrity or destination"
            )
        finally:
            with self.lock:
                self.conn = None
        if self.stop.is_set() and (self.op != "save" or error):
            error = "Cancelled"
        self.desk.done.emit(self, data, error)


class Desk(QObject):
    """One active operation and one latest queued generation per destination."""

    done = Signal(object, object, str)
    result = Signal(str, "QVariantMap", str)
    confirm = Signal()

    def __init__(self, parent: QObject, root: Path, mode: str):
        super().__init__(parent)
        self.root = root
        self.mode = mode
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.interrupter = QThreadPool(self)
        self.interrupter.setMaxThreadCount(1)
        self.current = self.pending = self.selection = None
        self.state = {}
        self.done.connect(self.publish, Qt.QueuedConnection)
        QGuiApplication.instance().aboutToQuit.connect(self.shutdown)

    @Slot()
    def cancel(self) -> None:
        """Signal cooperative cancellation and request server interruption."""
        job = self.current
        if job and not job.stop.is_set():
            job.stop.set()
            if job.op in ("sql", "rows", "db"):
                self.interrupter.start(job.interrupt)

    @Slot(str, "QVariantMap")
    def request(self, op: str, args: dict) -> None:
        """Bind all client selections to approved backend objects."""
        if op != self.mode and op not in (
            ("open",) if self.mode == "books" else ("rows", "sql")
        ):
            return
        self.pending = self.selection = None
        if op == "open":
            item = next(
                (x for x in self.state.get("items", []) if x["key"] == args.get("key")),
                None,
            )
            if not item:
                return
            args = {"item": item, "version": self.state["version"]}
        elif op in ("rows", "sql"):
            args["load"] = self.state.get("load")
            args["processing"] = self.state.get("processing")
        self.start(op, args)

    def start(self, op: str, args: dict) -> None:
        """Coalesce obsolete work."""
        if self.current and self.current.op != "save":
            self.cancel()
        self.pool.clear()
        self.current = Work(self, op, args)
        self.pool.start(self.current)

    @Slot(object, object, str)
    def publish(self, job: Work, data: dict, error: str) -> None:
        """Ignore stale workers and freeze exports on the Python side."""
        if job is not self.current:
            return
        self.current = None
        if job.stop.is_set() and job.op != "save":
            error = "Cancelled"
        if not error:
            if job.op == self.mode:
                self.state = data
            if job.op == "open" and job.args["item"]["status"] == "Verified":
                self.selection = (job.args, Path(job.args["item"]["key"]).suffix)
            if job.op == "sql" and data["rows"]:
                self.selection = (data, ".csv")
        self.result.emit(job.op, {} if error else data, error)

    @Slot(QUrl)
    def save(self, url: QUrl) -> None:
        """Validate a native destination and ask before replacing."""
        if not self.selection or self.current:
            self.result.emit("save", {}, "Selection changed. Reopen the result.")
            return
        try:
            if not url.isLocalFile() or url.host():
                raise ValueError
            path = Path(url.toLocalFile())
            selection, ext = self.selection
            self.pending = (path, destination(path, ext), selection, ext)
        except (ValueError, OSError, RuntimeError):
            self.result.emit(
                "save", {}, "Choose a matching local file outside the project."
            )
            return
        if self.pending[1] is None:
            self.approve(True)
        else:
            self.confirm.emit()

    @Slot(bool)
    def approve(self, yes: bool) -> None:
        """Publish only the exact confirmed destination."""
        pending, self.pending = self.pending, None
        if pending and yes:
            self.start("save", {"target": pending})
        else:
            self.result.emit("save", {}, "Cancelled")

    @Slot()
    def shutdown(self) -> None:
        """Drain both pools before QObject teardown."""
        self.cancel()
        self.current = None
        self.pool.clear()
        self.interrupter.waitForDone()
        self.pool.waitForDone()
