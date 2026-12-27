"""Load raw profiles only on explicit navigation or refresh."""

from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QGuiApplication

from datarefine.gui.profile_views import profile_snapshot
from datarefine.gui.snapshot import Stale


class ProfileTask(QRunnable):
    """Sanitize report exceptions before queued delivery."""

    def __init__(self, owner: "Profiles"):
        super().__init__()
        self.owner = owner
        self.token = owner.token

    def run(self) -> None:
        """Load without touching GUI objects on a worker."""
        data = {}
        try:
            data = self.owner.read_snapshot()
            error = ""
        except FileNotFoundError:
            error = f"Missing {self.owner.label} report"
        except Stale:
            error = f"Stale {self.owner.label} report"
        except Exception:  # noqa: BLE001 - never forward artifact contents
            error = f"Invalid {self.owner.label} report"
        self.owner.ready.emit(self.token, data, error)


class Profiles(QObject):
    """Serialize refreshes and invalidate outstanding deliveries on shutdown."""

    label = "profiling"

    def read_snapshot(self) -> dict:
        """Read this controller's fixed aggregate contract."""
        return profile_snapshot(self.root)

    ready = Signal(int, object, str)
    result = Signal("QVariantMap", str)

    def __init__(self, parent: QObject, root: Path):
        super().__init__(parent)
        self.root = root
        self.pool = QThreadPool(self)
        self.token = 0
        self.busy = False
        self.ready.connect(self.publish, Qt.QueuedConnection)
        QGuiApplication.instance().aboutToQuit.connect(self.shutdown)

    @Slot()
    def refresh(self) -> None:
        """Coalesce repeated requests."""
        if not self.busy:
            self.busy = True
            self.token += 1
            self.pool.start(ProfileTask(self))

    @Slot(int, object, str)
    def publish(self, token: int, data: dict, error: str) -> None:
        """Publish only the active generation."""
        if self.busy and token == self.token:
            self.busy = False
            self.result.emit(data, error)

    @Slot()
    def shutdown(self) -> None:
        """Drain the worker before tearing down QML."""
        self.token += 1
        self.pool.waitForDone()
