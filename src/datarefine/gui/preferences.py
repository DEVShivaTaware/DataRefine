"""Strict desktop-only preferences. Dataset journals own processing policies."""

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, replace
from importlib.metadata import version
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QObject,
    QStandardPaths,
    QUrl,
    Signal,
    Slot,
    qVersion,
)
from PySide6.QtGui import QGuiApplication

from datarefine.pipeline_publication import checked

from .page_export import destination


@dataclass(frozen=True)
class Preferences:
    """Defaults are the complete writable schema."""

    theme: str = "Dark"
    motion: str = "Standard"
    scale: int = 100
    contrast: bool = False
    focus: bool = True
    startup: int = 0
    remember: bool = False
    resume: bool = False
    collapsed: bool = False
    confirm: bool = False
    notices: bool = True
    rows: int = 50
    palette: str = "Classic"
    animation: bool = True
    legends: bool = True
    tips: bool = True
    compact: bool = True
    folder: str = "Documents"
    preview: bool = True
    poll: int = 3
    delay: int = 850
    sample: int = 3
    last: int = 0
    dataset: str = ""
    geometry: tuple = ()

    def __post_init__(self) -> None:
        choices = {
            "theme": ("Dark", "Light", "System"),
            "motion": ("Standard", "Reduced", "Off"),
            "scale": (100, 110, 120),
            "startup": range(13),
            "last": range(13),
            "rows": (25, 50, 100),
            "palette": ("Classic", "Accessible"),
            "folder": ("Documents", "Downloads", "Home"),
            "poll": (3, 5, 10, 30),
            "delay": (850, 1500, 3000),
            "sample": (2, 3, 5, 10),
        }
        for key, value in vars(self).items():
            if (
                type(value) is not type(self.__dataclass_fields__[key].default)
                or key in choices
                and value not in choices[key]
            ):
                raise ValueError
        if self.dataset and (
            not self.resume or not re.fullmatch("[a-f0-9]{32}", self.dataset)
        ):
            raise ValueError
        if self.geometry and (
            len(self.geometry) != 4
            or any(type(n) is not int or abs(n) > 100000 for n in self.geometry)
        ):
            raise ValueError


def read_preferences(folder: Path) -> Preferences:
    """Migrate the version-one appearance subset without enabling watchers."""
    if folder.resolve() != folder:
        raise ValueError
    path = checked(folder, "desktop.json")
    if not path.exists():
        return Preferences()
    with path.open("rb") as f:
        raw = f.read(8193)
    if len(raw) > 8192:
        raise ValueError
    data = json.loads(raw)
    if type(data) is not dict or type(data.get("version")) is not int:
        raise ValueError
    schema = data.pop("version")
    if schema == 1 and set(data) <= {"theme", "reduced"}:
        reduced = data.get("reduced", False)
        if type(reduced) is not bool:
            raise ValueError
        return Preferences(
            theme=data.get("theme", "Dark"), motion="Reduced" if reduced else "Standard"
        )
    if (
        schema != 2
        or set(data) != set(vars(Preferences()))
        or type(data["geometry"]) is not list
    ):
        raise ValueError
    data["geometry"] = tuple(data["geometry"])
    return Preferences(**data)


def save_preferences(folder: Path, prefs: Preferences) -> None:
    """Replace a local settings file only after a complete write."""
    if folder.resolve() != folder:
        raise ValueError
    folder.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
            tmp = Path(f.name)
            f.write(json.dumps(dict(version=2, **asdict(prefs))).encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, checked(folder, "desktop.json"))
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


class Desktop(QObject):
    """Expose only supported controls to local QML."""

    changed = Signal()

    def __init__(self, engine: QObject, folder: Path | None) -> None:
        super().__init__(engine)
        self.engine, self.folder = engine, folder
        self.message = ""
        try:
            self.current = read_preferences(folder) if folder else Preferences()
        except (OSError, ValueError, TypeError, RecursionError, RuntimeError):
            self.current = Preferences()
            self.message = "Preferences unreadable. Using defaults. Restore defaults or edit a preference to save."
        self.about = f"DataRefine {version('datarefine')}  ·  Qt {qVersion()}"
        self.apply()

    def apply(self) -> None:
        for timer, ms in (
            (self.engine.live.poll, self.current.poll * 1000),
            (self.engine.tables.timer, self.current.poll * 1000),
            (self.engine.live.delay, self.current.delay),
            (self.engine.tables.delay, self.current.delay),
        ):
            if timer.interval() != ms:
                timer.setInterval(ms)
        self.changed.emit()

    @Property("QVariantMap", notify=changed)
    def data(self) -> dict:
        return dict(**asdict(self.current), message=self.message, about=self.about)

    @Property(QUrl, notify=changed)
    def directory(self) -> QUrl:
        path = Path(
            QStandardPaths.writableLocation(
                getattr(QStandardPaths, self.current.folder + "Location")
            )
        )
        try:
            destination(path / "example.csv")
        except (ValueError, OSError, RuntimeError):
            return QUrl()
        return QUrl.fromLocalFile(str(path))

    def update(self, prefs: Preferences) -> None:
        try:
            if self.folder:
                save_preferences(self.folder, prefs)
        except (ValueError, OSError, RuntimeError):
            self.message = "Could not save preferences. Check local permissions."
            self.changed.emit()
            return
        self.current = prefs
        self.message = "Saved locally" if prefs.notices else ""
        self.apply()

    @Slot(str, "QVariant")
    def setValue(self, key: str, value: object) -> None:
        try:
            if key in ("last", "dataset", "geometry") or key not in vars(self.current):
                raise ValueError
            self.update(
                replace(
                    self.current,
                    **(
                        {key: value, "dataset": ""}
                        if key == "resume" and value is False
                        else {key: value}
                    ),
                )
            )
        except (TypeError, ValueError):
            self.message = "Unsupported preference"
            self.changed.emit()

    @Slot(bool)
    def restore(self, confirmed: bool) -> None:
        if confirmed:
            self.update(Preferences())

    def initialize(self, window: QObject) -> None:
        p = self.current
        if p.geometry:
            x, y, w, h = p.geometry
            screens = [s.availableGeometry() for s in QGuiApplication.screens()]
            r = next((s for s in screens if s.contains(x, y)), screens[0])
            w, h = min(r.width(), max(w, 720)), min(r.height(), max(h, 540))
            window.setGeometry(
                max(r.x(), min(x, r.right() - w + 1)),
                max(r.y(), min(y, r.bottom() - h + 1)),
                w,
                h,
            )
        window.setProperty("page", p.last if p.remember else p.startup)
        if p.dataset:
            window.setProperty("resuming", True)
            window.setProperty("tablesOpen", True)
            self.engine.tables.request("resume", {"id": p.dataset})

    @Slot()
    def rememberWindow(self) -> None:
        if not self.folder or self.message.startswith("Preferences unreadable"):
            return
        w = self.engine.rootObjects()[0]
        p = self.current
        key = (
            self.engine.tables.model["view"].get("id", "")
            if p.resume and w.property("tablesOpen")
            else ""
        )
        self.update(
            replace(
                p,
                last=w.property("page") if p.remember else 0,
                dataset=key,
                collapsed=w.property("collapsed"),
                geometry=(w.x(), w.y(), w.width(), w.height()),
            )
        )
