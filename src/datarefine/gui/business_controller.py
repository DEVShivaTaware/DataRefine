"""One asynchronous refresh boundary for the four retail pages."""

from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Slot

from datarefine.gui.aggregate_export import AggregateController
from datarefine.gui.business_views import Business, load_business


class Analytics(AggregateController):
    """Retain the last complete generation through rejected refreshes."""

    label = "analytics"

    def __init__(self, parent: QObject, root: Path):
        super().__init__(parent, root)
        self.current: Business | None = None
        self.selection: tuple | None = None
        self.stale = False
        self._defaults: dict[int, tuple[dict, tuple | None]] = {}

    def read_snapshot(self) -> Business:
        """Executed by the shared profile task, off the Qt thread."""
        return load_business(self.root)

    @Slot(int, object, str)
    def publish(self, token: int, data: object, error: str) -> None:
        """Swap once, then notify the active view on the Qt thread."""
        if not self.busy or token != self.token:
            return
        self.busy = False
        self.selection = None
        if not error and not isinstance(data, Business):
            error = "Invalid analytics report"
        self.stale = bool(error)
        if not error and isinstance(data, Business):
            self._defaults.clear()
            self.current = data
        self.result.emit(self.current.info if self.current else {}, error)

    @Slot(int, int, int, int, str, int, bool, int, result="QVariantMap")
    def view(
        self,
        index: int,
        tab: int,
        metric: int,
        top: int,
        search: str,
        sort: int,
        desc: bool,
        page: int,
    ) -> dict:
        """Limit both display and export to an approved view."""
        self.selection = None
        if self.current:
            try:
                # Retain at most one default page per route for this generation.
                default = (
                    (tab, metric, top, search, page) == (0, 0, 10, "", 0)
                    and sort == (0 if index == 0 else 1)
                    and desc == (index != 0)
                )
                if default and index in self._defaults:
                    model, selection = self._defaults[index]
                    if not self.stale:
                        self.selection = selection
                    return model
                model, table, rows = self.current.view(
                    index, tab, metric, top, search, sort, desc, page
                )
                if rows and not self.stale:
                    self.selection = table.export(rows)
                if default and not self.stale:
                    self._defaults[index] = model, self.selection
                return model
            except (ValueError, IndexError, KeyError):
                pass
        return {}

    @Slot(QUrl)
    def save(self, url: QUrl) -> None:
        """Only Python-projected data can reach the shared exporter."""
        if self.selection and not self.stale:
            self.request_export(url, self.selection)
        else:
            self.done.emit("Refresh or select a valid page.")
