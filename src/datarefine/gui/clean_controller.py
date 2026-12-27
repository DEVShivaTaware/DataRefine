"""Thread-safe delivery of historical cleaning snapshots and audit exports."""

from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Slot

from datarefine.gui.aggregate_export import AggregateController
from datarefine.gui.clean_views import GROUPS, clean_snapshot
from datarefine.gui.page_export import safe_text

HEADERS = (
    "id",
    "name",
    "group",
    "stamp",
    "field",
    "rule",
    "before",
    "after",
    "affected",
    "modified",
    "flagged",
    "removed",
    "quarantined",
    "seconds",
)
LIMIT = sum(map(len, GROUPS.values()))


def audit_rows(records: list, ids: list) -> list:
    """Accept only unique step numbers. Export values come from the validated snapshot."""
    if not (
        0 < len(ids) <= len(records) <= LIMIT
        and all(type(i) is int and 1 <= i <= len(records) for i in ids)
        and len(set(ids)) == len(ids)
    ):
        raise ValueError
    return [[safe_text(str(records[i - 1][key])) for key in HEADERS] for i in ids]


class Cleaning(AggregateController):
    """Reuse the profile worker contract with a separate audit cache."""

    label = "cleaning"
    unit = "audit steps"

    def __init__(self, parent: QObject, root: Path):
        super().__init__(parent, root)
        self.records = []
        self.result.connect(self.remember)

    def read_snapshot(self) -> dict:
        """Read approved audit reports only."""
        return clean_snapshot(self.root)

    @Slot("QVariantMap", str)
    def remember(self, data: dict, error: str) -> None:
        """Retain only approved rows for subsequent export."""
        self.records = [] if error else data["operations"]

    @Slot(QUrl, "QVariantList")
    def save(self, url: QUrl, ids: list) -> None:
        """Export only the selected approved steps."""
        try:
            rows = audit_rows(self.records, ids)
        except ValueError:
            self.done.emit("Invalid audit selection")
            return
        self.request_export(url, (list(HEADERS), rows))
