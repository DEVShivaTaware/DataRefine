"""Single-reader generic dataset controller. No private source path enters QML state."""

import shutil
import tempfile
import time
from pathlib import Path
from threading import Event

from PySide6.QtCore import (
    Property,
    QFileSystemWatcher,
    QObject,
    Qt,
    QThreadPool,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication

from datarefine.acquisition import sha256_file
from datarefine.gui.inventory import cleanup
from datarefine.pipeline import pipeline_lock
from datarefine.pipeline_publication import checked
from datarefine.tabular import GENERIC, RETAIL, Issue, check
from datarefine.tabular import library as lib
from datarefine.tabular import storage as db
from datarefine.tabular.charts import chart
from datarefine.tabular.source import identity


class Tables(QObject):
    """Serialize proposals, switching, chart requests and automatic updates."""

    changed = Signal()
    stage = Signal(str)
    delivered = Signal(object)

    def __init__(self, parent: QObject, root: Path) -> None:
        super().__init__(parent)
        self.root = root
        self.model = {
            "profiles": [RETAIL.name, GENERIC.name],
            "items": [],
            "view": {},
            "preview": {},
            "proposal": {},
            "query": {},
            "busy": False,
            "status": "Choose a file or open a verified dataset",
            "watch": False,
            "step": "library",
            "elapsed": 0,
        }
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.stop = Event()
        self.path = self.draft = self.proposal = self.config = self.lease = None
        self.last_view = None
        self.closed = False
        self.stage.connect(self.progress, Qt.QueuedConnection)
        self.delivered.connect(self.finish, Qt.QueuedConnection)
        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self.hint)
        self.watcher.directoryChanged.connect(self.poll)
        self.timer = QTimer(self)
        self.timer.setInterval(3000)
        self.timer.timeout.connect(self.poll)
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.setInterval(850)
        self.delay.timeout.connect(self.sync)
        self.pending = False
        QGuiApplication.instance().aboutToQuit.connect(self.shutdown)

    @Property("QVariantMap", notify=changed)
    def data(self) -> dict:
        return self.model

    @Slot(str)
    def progress(self, msg: str) -> None:
        if self.model["busy"]:
            self.model["status"] = msg
            self.changed.emit()

    def tick(self) -> None:
        if self.stop.is_set():
            raise InterruptedError

    def stamp(self) -> tuple:
        try:
            return identity(self.watched)
        except (OSError, ValueError):
            return ()

    @Slot()
    def hint(self) -> None:
        if self.model["watch"]:
            self.seen = self.stamp()
            if self.model["busy"]:
                self.pending = True
            else:
                self.delay.start()
            self.model["status"] = "Change detected · waiting for stable source"
            self.changed.emit()

    @Slot()
    def poll(self) -> None:
        if not self.model["watch"]:
            return
        s = self.stamp()
        if s and str(self.watched) not in self.watcher.files():
            self.watcher.addPath(str(self.watched))
        if s != self.seen:
            self.hint()

    @Slot()
    def sync(self) -> None:
        if self.model["watch"]:
            if self.model["busy"]:
                self.pending = True
            else:
                self.request("sync", {})

    @Slot(bool)
    def watch(self, on: bool) -> None:
        if on == self.model["watch"]:
            return
        if on:
            try:
                v = self.model["view"]
                check(v["format"] == "csv" and not self.model["busy"])
                self.watched = Path(lib.state(self.home(v["id"]))["path"])
                identity(self.watched)
            except (OSError, ValueError, KeyError):
                self.model["status"] = "CSV source unavailable"
                self.changed.emit()
                return
            self.seen = None
            self.watcher.addPath(str(self.watched.parent))
            self.timer.start()
            self.model["watch"] = True
            self.poll()
        else:
            self.model["watch"] = self.pending = False
            self.timer.stop()
            self.delay.stop()
            paths = self.watcher.files() + self.watcher.directories()
            if paths:
                self.watcher.removePaths(paths)
        self.changed.emit()

    def home(self, key: str) -> Path:
        return checked(self.root, db.token(key))

    @Slot(str, "QVariantMap")
    def request(self, op: str, args: dict) -> None:
        if self.closed or self.model["busy"]:
            return
        if op=="cleanup" and (self.model["watch"] or not self.model["view"]):return
        if op not in ("sync", "query", "chart", "save", "refresh"):
            self.watch(False)
        self.stop.clear()
        self.model.update(busy=True, status="Working · " + op)
        self.changed.emit()
        self.pool.start(lambda: self.worker(op, args))

    def worker(self, op: str, args: dict) -> None:
        t = time.perf_counter()
        try:
            if self.lease is None:
                check(self.root.resolve() == self.root)
                self.root.mkdir(parents=True, exist_ok=True)
                lease = pipeline_lock(self.root)
                lease.__enter__()
                self.lease = lease
            result = self.work(op, args)
        except Issue as exc:
            result = {"status": str(exc)}
        except InterruptedError:
            result = {"status": "Cancelled · prior publication retained"}
        except Exception:  # noqa: BLE001 - sanitize all parser and driver failures
            result = {
                "status": "Operation failed · check format, file access, workspace lock and Docker"
            }
        if op == "open" and "view" not in result and self.last_view:
            result.update(step="active", view=self.last_view, query={})
        self.delivered.emit(
            dict(busy=False, elapsed=round(time.perf_counter() - t, 3), **result)
        )

    def clear(self) -> None:
        if self.draft:
            self.draft.cleanup()
        self.draft = self.proposal = self.config = None

    def work(self, op: str, args: dict) -> dict:
        """Never allow an arbitrary SQL expression, directory or filename as a command."""
        if op=="cleanup":
            check(self.lease is not None and self.model["view"]["id"]==args["id"])
            return cleanup(self.home(args["id"]),args)
        if op in ("library", "retail"):
            self.clear()
            if op == "retail":
                self.last_view = None
            elif self.model["view"]:
                self.last_view = self.model["view"]
            return {
                "items": lib.inventory(self.root),
                "step": op,
                "view": {},
                "preview": {},
                "proposal": {},
                "query": {},
                "status": "Select a dataset or import a file",
            }
        if op == "preview":
            self.clear()
            url = QUrl(args["url"])
            check(url.isLocalFile() and not url.host(), "Choose a local file")
            self.path = Path(url.toLocalFile())
            identity(self.path)
            check(not self.path.is_relative_to(self.root))
            self.draft = tempfile.TemporaryDirectory(dir=self.root)
            self.src = Path(self.draft.name) / ("source" + self.path.suffix.lower())
            self.hash, self.info = lib.prepare(
                self.path, self.src, args["options"], self.tick
            )
            if "columns" not in self.info:
                return {
                    "step": "sheets",
                    "status": "Choose one visible worksheet",
                    "preview": self.info,
                    "proposal": {},
                }
            return {
                "preview": self.info,
                "proposal": {},
                "step": "schema",
                "status": "Sample inference · review roles and protect private columns",
            }
        if op == "review":
            check(self.draft and sha256_file(self.src) == self.hash)
            cols = args["columns"]
            check(len(cols) == len(self.info["columns"]))
            for c, original in zip(cols, self.info["columns"], strict=True):
                c.pop("sample", None)
                c["inferred"] = original["inferred"]
                check(
                    original["role"] != "Sensitive"
                    or c["role"] in ("Sensitive", "Excluded"),
                    "Detected private fields must remain protected",
                )
                if c["role"] in ("Sensitive", "Excluded"):
                    c.update(
                        policy="Preserve",
                        constant="",
                        currency="",
                        low="",
                        high="",
                        additive=False,
                    )
            self.config = {k: self.info[k] for k in ("options", "labels", "worksheet")}
            self.config.update(columns=cols, drop=bool(args["drop"]))
            self.proposal = lib.review(
                self.src,
                self.config,
                cols,
                self.config["drop"],
                self.tick,
                self.stage.emit,
            )
            return {
                "proposal": self.proposal[0],
                "step": "review",
                "status": "Full proposal · no database writes yet",
            }
        if op == "edit":
            return {"step": "schema", "status": "Review schema and policies"}
        if op == "commit":
            check(
                self.proposal
                and self.model["step"] == "review"
                and args.get("approved") is True
                and sha256_file(self.src) == self.hash
            )
            report = self.proposal[0]
            check(
                report["processed"] > 0
                and all(
                    not c.get("invalid") or c["policy"] == "Quarantine invalid"
                    for c in report["columns"]
                ),
                "Review invalid fields or quarantine them before import",
            )
            home, s = lib.create(self.root, args["name"], self.path)
            view = lib.publish(
                home,
                s,
                self.src,
                self.config,
                self.proposal,
                "Import",
                self.tick,
                self.stage.emit,
            )
            self.clear()
        else:
            v = self.model["view"]
            key = (
                args["id"] if op in ("open", "resume", "archive", "rename", "remove") else v["id"]
            )
            home = self.home(key)
            s = lib.state(home)
            if op in ("archive", "rename", "remove"):
                check(not v)
                if self.last_view and self.last_view["id"] == key:
                    self.last_view = None
                if op == "remove":
                    check(s["archived"] and args.get("approved") is True)
                    lib.check_inventory(home, s, removing=True)
                    db.remove(home)
                    shutil.rmtree(home)
                else:
                    if op == "archive":
                        s["archived"] = not s["archived"]
                    else:
                        s["name"] = lib.name_ok(args["name"])
                    lib.write_state(home, s)
                return {"items": lib.inventory(self.root), "status": "Library updated"}
            check(not s["archived"])
            if op == "resume":
                check(not s["pending"] and s["active"], "Open the library to review recovery")
                view, table = lib.open_version(home, s, self.tick, False)
                db.verify(home, s["active"], view["profile"]["columns"], table, self.tick)
            elif op == "open":
                lib.recover(home, s)
                check(
                    s["active"],
                    "Incomplete import · archive and remove this entry before retrying",
                )
                view, _ = lib.open_version(home, s, self.tick)
            else:
                check(s["active"] == v["active"])
                if op in ("sync", "refresh"):
                    with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                        view = lib.refresh(
                            home,
                            s,
                            Path(tmp) / ("source." + s["format"]),
                            self.tick,
                            self.stage.emit,
                            op == "refresh",
                        )
                elif op == "query":
                    return {
                        "query": db.query(
                            home,
                            s["active"],
                            v["profile"]["columns"],
                            int(args["index"]),
                            args["mode"],
                            int(args["last"]),
                        ),
                        "status": "Verified read-only query",
                    }
                else:
                    check(op in ("chart", "save"))
                    spec = {
                        k: args[k] for k in ("mode", "x", "y", "group", "agg", "filter")
                    }
                    _, table = lib.open_version(home, s, self.tick, False)
                    plot = chart(v["profile"], table, spec)
                    if op == "save":
                        s["chart"] = spec
                        lib.write_state(home, s)
                    return {
                        "view": dict(v, chart=plot, spec=spec),
                        "status": "Chart saved" if op == "save" else "Chart updated",
                    }
        if op == "sync" and self.model["view"].get("spec") != view["spec"]:
            spec = self.model["view"]["spec"]
            try:
                _, table = lib.open_version(
                    home,
                    s if s["active"] == view["active"] else lib.state(home),
                    self.tick,
                    False,
                )
                view.update(chart=chart(view["profile"], table, spec), spec=spec)
            except Issue:
                pass
        return {
            "view": view,
            "step": "active",
            "query": {},
            "preview": {},
            "proposal": {},
            "items": lib.inventory(self.root),
            "status": "Verified · " + view["manifest"]["change"],
        }

    @Slot(object)
    def finish(self, result: dict) -> None:
        if self.closed:
            return
        self.model.update(result)
        if self.model["step"] == "active":
            self.last_view = None
        if self.pending and self.model["watch"]:
            self.pending = False
            self.delay.start()
        self.changed.emit()

    @Slot()
    def cancel(self) -> None:
        self.stop.set()

    @Slot()
    def shutdown(self) -> None:
        self.closed = True
        self.watch(False)
        self.cancel()
        self.pool.waitForDone()
        self.clear()
        if self.lease:
            self.lease.__exit__(None, None, None)
            self.lease = None
