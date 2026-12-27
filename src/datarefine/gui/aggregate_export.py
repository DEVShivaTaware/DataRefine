"""Thread-safe delivery of aggregate exports."""

import os
from pathlib import Path
from threading import Event

from PySide6.QtCore import QObject, QRunnable, Qt, QUrl, Signal, Slot

from datarefine.gui.page_export import destination, publish_csv
from datarefine.gui.profile_controller import Profiles


class Export(QRunnable):
    """Write just the selected aggregate rows."""

    def __init__(
        self,
        owner: "AggregateController",
        headers: list,
        rows: list,
        path: Path,
        expected: os.stat_result | None,
    ):
        super().__init__()
        self.owner = owner
        self.target = (headers, rows, path, expected)

    def run(self) -> None:
        """Keep the destination private."""
        try:
            publish_csv(*self.target, self.owner.stop, self.owner.progress.emit)
            result = f"Exported {len(self.target[1])} {self.owner.unit}"
        except InterruptedError:
            result = "Export cancelled"
        except Exception:  # noqa: BLE001 - redact all filesystem errors
            result = "Export failed. Check the destination."
        self.owner.done.emit(result)


class AggregateController(Profiles):
    """Share bounded CSV publication and overwrite handling across report viewers."""

    unit = "rows"
    confirm = Signal()
    progress = Signal(int)
    done = Signal(str)

    def __init__(self, parent: QObject, root: Path):
        super().__init__(parent, root)
        self.pending = None
        self.stop = Event()
        self.writing = False
        self.done.connect(self.finished, Qt.QueuedConnection)

    def request_export(self, url: QUrl, selection: tuple) -> None:
        """Freeze the filtered selection and check the native dialog result."""
        if self.writing or self.pending:
            return
        try:
            if self.busy or not url.isLocalFile() or url.host():
                raise ValueError
            path = Path(url.toLocalFile())
            self.pending = (*selection, path, destination(path))
        except (ValueError, OSError, RuntimeError):
            self.done.emit("Choose a local CSV outside the project.")
            return
        if self.pending[3] is None:
            self.approve(True)
        else:
            self.confirm.emit()

    @Slot(bool)
    def approve(self, answer: bool) -> None:
        """Require explicit approval before replacing a file."""
        target, self.pending = self.pending, None
        if not target:
            return
        if answer:
            self.stop.clear()
            self.writing = True
            self.pool.start(Export(self, *target))
        else:
            self.done.emit("Export cancelled")

    @Slot()
    def cancel(self) -> None:
        """Cancel before publication."""
        self.stop.set()

    @Slot(str)
    def finished(self, _status: str) -> None:
        """Release the single export guard."""
        self.writing = False

    @Slot()
    def shutdown(self) -> None:
        """Cancel pending exports and drain queued work."""
        self.cancel()
        super().shutdown()
