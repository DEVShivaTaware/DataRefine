"""Qt boundary for cancellable page exports and latest-request-only queries."""

from pathlib import Path
from threading import Event

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication

from datarefine.gui.explore import Invalid, Mismatch, Request, display, fetch
from datarefine.gui.page_export import destination, save_page


class Read(QRunnable):
    """Run one validated query off the UI thread."""

    def __init__(self, owner: "Explorer", options: dict, step: int):
        super().__init__()
        self.owner = owner
        self.options = options
        self.prior = owner.page
        self.version = owner.version
        self.step = step

    def run(self) -> None:
        """Map errors to fixed messages and never expose a driver exception."""
        try:
            page = fetch(
                self.owner.root, Request(**self.options), self.prior, self.step
            )
            rows = [{"cells": display(r), "flags": list(r[10:])} for r in page.rows]
            self.owner.completed.emit(self.version, page, rows, "")
            return
        except Invalid:
            error = "Invalid filters"
        except Mismatch:
            error = "Load verification failed"
        except Exception:  # noqa: BLE001 - never forward driver errors
            error = "Database unavailable or query timed out"
        self.owner.completed.emit(self.version, None, [], error)


class Write(QRunnable):
    """Write the page frozen at dialog acceptance."""

    def __init__(self, owner: "Explorer", target: tuple):
        super().__init__()
        self.owner = owner
        self.target = target

    def run(self) -> None:
        """Report only actual progress and sanitized completion."""
        try:
            save_page(*self.target, self.owner.stop, self.owner.progress.emit)
            result = f"Exported {len(self.target[0].rows)} rows"
        except InterruptedError:
            result = "Export cancelled"
        except Exception:  # noqa: BLE001 - never forward private paths
            result = "Export failed. Check the destination."
        self.owner.done.emit(result)


class Explorer(QObject):
    """Keep Python cursors private and coalesce queued requests."""

    completed = Signal(int, object, object, str)
    arrived = Signal(int, object, object, str)
    result = Signal("QVariantMap")
    progress = Signal(int)
    done = Signal(str)
    confirm = Signal()

    def __init__(self, parent: QObject, root: Path):
        super().__init__(parent)
        self.root = root
        self.page = None
        self.version = 0
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.writer = QThreadPool(self)
        self.stop = Event()
        self.pending = None
        self.saving = False
        self.completed.connect(self.publish, Qt.QueuedConnection)
        self.done.connect(self.finished, Qt.QueuedConnection)
        QGuiApplication.instance().aboutToQuit.connect(self.shutdown)

    @Slot()
    def invalidate(self) -> None:
        """Invalidate in-flight work immediately, including during debounce."""
        self.version += 1
        self.pool.clear()

    @Slot("QVariantMap", int)
    def query(self, options: dict, step: int) -> None:
        """Submit the newest request."""
        self.invalidate()
        self.pool.start(Read(self, options, step))

    @Slot(int, object, object, str)
    def publish(self, version: int, page: object, rows: list, error: str) -> None:
        """Only publish a matching generation on the GUI thread."""
        # Deliver completion observers on the GUI thread before a result handler
        # can unblock another worker or issue a newer request.
        self.arrived.emit(version, page, rows, error)
        if version != self.version:
            return
        self.page = page
        data = {"error": error, "rows": rows}
        if page:
            data.update(total=page.total, matches=page.matches, number=page.number)
        self.result.emit(data)

    @Slot(QUrl)
    def exportPage(self, url: QUrl) -> None:
        """Request explicit confirmation before replacing a local CSV."""
        if self.saving:
            return
        try:
            if (
                not url.isLocalFile()
                or url.host()
                or not self.page
                or not self.page.rows
            ):
                raise ValueError
            path = Path(url.toLocalFile())
            self.pending = (self.page, path, destination(path))
        except (OSError, ValueError, RuntimeError):
            self.done.emit("Choose a local CSV outside the project.")
            return
        if self.pending[2] is not None:
            self.confirm.emit()
        else:
            self.approve(True)

    @Slot(bool)
    def approve(self, accepted: bool) -> None:
        """Start only the confirmed export."""
        target, self.pending = self.pending, None
        if accepted and target and not self.saving:
            self.stop.clear()
            self.saving = True
            self.writer.start(Write(self, target))
        else:
            self.done.emit("Export cancelled")

    @Slot(str)
    def finished(self, _message: str) -> None:
        """Allow another export."""
        self.saving = False

    @Slot()
    def cancel(self) -> None:
        """Request cancellation before publication."""
        self.stop.set()

    @Slot()
    def shutdown(self) -> None:
        """Drain workers before destroying the engine."""
        self.invalidate()
        self.cancel()
        self.pool.waitForDone()
        self.writer.waitForDone()
