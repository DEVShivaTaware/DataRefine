"""Read-only readiness probes and bounded local measurements."""

import json
import platform
import re
import shutil
import time
from collections import deque
from importlib.metadata import version
from pathlib import Path
from threading import Event

from PySide6.QtCore import (
    Property,
    QObject,
    Qt,
    QThreadPool,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication

from datarefine import pipeline as cli
from datarefine.config import PROJECT_ROOT, load_database_settings, load_settings
from datarefine.database.connection import transaction
from datarefine.generation import analyst_for
from datarefine.pipeline_publication import checked
from datarefine.tabular import check
from datarefine.tabular import library as lib
from datarefine.tabular import storage as db

from .inventory import generation
from .library import destination, manifest, write_file
from .reports import _read

REPORTS = {
    p for paths in cli.OUTPUT_PATHS.values() for p in paths if p.startswith("reports/")
}


def size(n: int) -> str:
    return f"{n / 1048576:,.2f} MiB"


def sources(root: Path, deep: bool) -> str:
    """Use approved binary reads only, including for workbook verification."""
    data = json.loads(_read(root, "quality/dataset_metadata.json"))
    lines = []
    for filename, key in (
        (cli.WORKBOOK_NAME, "original"),
        (cli.CSV_NAME, "generated_csv"),
    ):
        path = checked(root, "data/raw/" + filename)
        expected = data[key + "_sha256"]
        check(
            re.fullmatch("[a-f0-9]{64}", expected)
            and path.is_file()
            and path.stat().st_size == data[key + "_file_size_bytes"]
        )
        if deep:
            check(cli.sha256_file(path) == expected)
        lines.append(
            f"{path.suffix.upper()}  {size(path.stat().st_size)}  ·  {'verified' if deep else 'expected'} SHA-256 {expected}"
        )
    return "\n".join(lines)


def database(root: Path, home: Path | None, gen: str) -> str:
    """Never transmit credentials, DSNs or unvalidated identifiers."""

    def probe(cur, role: str, schema: str) -> str:
        cur.execute(
            "SELECT current_database(),current_user,current_setting('server_version_num')::int,pg_database_size(current_database()),current_setting('transaction_read_only'),has_schema_privilege(%s,'USAGE')",
            (schema,),
        )
        name, user, n, total, ro, usage = cur.fetchone()
        check(
            user == role
            and usage
            and ro == "on"
            and re.fullmatch("[a-zA-Z0-9_]{1,64}", name)
        )
        return f"PostgreSQL {n // 10000}.{n % 10000}  ·  {name} / {schema}  ·  {'reader' if home else 'analyst'} read-only  ·  {size(total)} database  ·  connect {3 if home else 5}s / query 30s"

    if home:
        with db.session(home, "reader") as cur:
            return probe(cur, "reader", "g" + db.token(gen))
    settings = analyst_for(root, load_database_settings())
    with transaction(settings, "analyst") as conn:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            return probe(cur, settings.analyst_user, "datarefine")


def inspect(root: Path, library: Path, key: str, gen: str, deep: bool) -> dict:
    start = time.perf_counter()
    rows = []
    result = {
        "checks": rows,
        "deep": deep,
        "retired": "",
        "profile": "Generic" if key else "Retail",
    }

    def run(title, action, hint):
        try:
            detail = action()
        except Exception:  # noqa: BLE001 - external failures never cross the boundary
            rows.append({"title": title, "ok": False, "detail": hint})
        else:
            rows.append({"title": title, "ok": True, "detail": detail})

    def prerequisites():
        checks = cli._checks(load_settings(), False, quick=True)
        for row in checks:
            ok = row["status"] == "passed"
            rows.append(
                {
                    "title": row["name"],
                    "ok": ok,
                    "detail": (
                        "Ready" if ok else "Review CLI doctor and local configuration"
                    )
                    if not row["name"].startswith("Docker")
                    else (
                        "Available" if ok else "Start Docker Desktop and check Compose"
                    ),
                }
            )
        return (
            f"Python {platform.python_version()}  ·  Qt for Python {version('PySide6')}"
        )

    def lock():
        file = checked(PROJECT_ROOT, "logs/pipeline.lock")
        if file.exists() and file.stat().st_size:
            with cli.pipeline_lock(PROJECT_ROOT):
                return "Available at inspection"
        check(not file.exists())
        return "No lock file"

    def inventory():
        t = time.perf_counter()
        check(library.resolve() == library)
        count = (
            sum(
                1
                for p in library.iterdir()
                if re.fullmatch("[a-f0-9]{32}", p.name)
                and checked(library, p.name + "/state.json").is_file()
            )
            if library.exists()
            else 0
        )
        report = sum(checked(PROJECT_ROOT, p).stat().st_size for p in REPORTS)
        processed = (
            checked(PROJECT_ROOT, "data/processed/cleaned_retail.csv").stat().st_size
        )
        result["inventoryMs"] = round((time.perf_counter() - t) * 1000, 2)
        return f"{count} generic entries + retail  ·  {size(shutil.disk_usage(PROJECT_ROOT).free)} free\nRetail processed {size(processed)}  ·  {len(REPORTS)} reports {size(report)}  ·  temporary usage not tracked"

    def generic():
        home = checked(library, db.token(key))
        s = lib.state(home)
        check(s["active"] == gen and not s["pending"])
        a = generation(home, s, "active", deep)
        if s["retired"] and s["previous"]:
            generation(home, s, "previous", False)
            r = generation(home, s, "retired", True)
            result.update(retired=s["retired"], reclaim=size(r["bytes"]))
        return f"{s['format'].upper()} snapshot {size(a['source'])}  ·  processed {size(a['processed'])}  ·  reports {size(a['bytes'] - a['source'] - a['processed'])}  ·  previous {'retained' if s['previous'] else 'none'}  ·  {'verified' if deep else 'expected'} SHA-256 {a['hash']}"

    def artifacts():
        _, _, hashes = manifest(PROJECT_ROOT)
        for p in REPORTS:
            check(cli.sha256_file(checked(PROJECT_ROOT, p)) == hashes[p[8:]])
        state = cli.status()
        check(not state["warnings"] and state["executive_report_available"])
        return f"{len(REPORTS)} report checksums matched · CLI status current"

    run(
        "Environment",
        prerequisites,
        "Run CLI doctor and review the virtual environment",
    )
    run(
        "Pipeline lock",
        lock,
        "Busy or inaccessible. Wait for the owner. Never delete locks.",
    )
    run(
        "Storage",
        inventory,
        "Check missing files, permissions and disk capacity. Keep 2 GiB free.",
    )
    if key:
        run(
            "Generic snapshot",
            generic,
            "Check pending publication or changed files. Reopen the library for recovery.",
        )
    run(
        "Active database",
        lambda: database(root, checked(library, db.token(key)) if key else None, gen),
        "Unavailable. Verify Docker, role and service health. Run doctor.",
    )
    run(
        "Retail sources",
        lambda: sources(PROJECT_ROOT, deep),
        "Missing or mismatched source. Stop processing, check CSV schema and binary workbook. Restore only with approval.",
    )
    if deep:
        run(
            "Retail analytics",
            artifacts,
            "Missing, corrupt or stale artifacts. Review CLI status and publication history.",
        )
    result.update(
        ready=all(r["ok"] for r in rows),
        stamp=cli.utc_now()[:19],
        elapsed=round(time.perf_counter() - start, 3),
    )
    return result


class Health(QObject):
    """One diagnostic job at a time. No data sampling when hidden."""

    changed = Signal()
    measured = Signal()

    @Property("QVariantMap", notify=measured)
    def resources(self) -> dict:
        """Isolate live samples from the expensive diagnostic checks model."""
        return {"metrics": self.state["metrics"], "history": self.state["history"]}
    delivered = Signal(object, object)

    def __init__(self, engine: QObject) -> None:
        super().__init__(engine)
        self.engine = engine
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.delivered.connect(self.finish, Qt.QueuedConnection)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.sample)
        self.history = deque(maxlen=60)
        self.started = time.monotonic()
        self.closed = False
        self.state = {
            "busy": False,
            "checks": [],
            "message": "",
            "preview": "",
            "last": "",
            "metrics": "",
            "history": [],
        }
        try:
            import psutil

            self.process = psutil.Process()
        except ImportError:
            self.process = None
        self.cached = None
        QGuiApplication.instance().aboutToQuit.connect(self.shutdown)
        engine.tables.changed.connect(self.invalidate)
        engine.live.changed.connect(self.invalidate)

    def identity(self) -> tuple:
        v = self.engine.tables.model["view"]
        return (
            self.engine.controller.root,
            self.engine.tables.root,
            v.get("id", ""),
            v.get("active", ""),
        )

    @Slot()
    def invalidate(self) -> None:
        if self.cached and (
            self.cached != self.identity()
            or (
                self.state.get("retired")
                and self.engine.tables.model["status"].startswith(
                    "Retired generation removed"
                )
            )
        ):
            self.cached = None
            self.state.update(
                checks=[],
                preview="",
                last="",
                retired="",
                message="Dataset changed · refresh inspection",
            )
            self.changed.emit()

    @Property("QVariantMap", notify=changed)
    def data(self) -> dict:
        return self.state

    @Slot(bool)
    def visible(self, on: bool) -> None:
        if on and not self.closed:
            self.sample()
            self.timer.start(self.engine.desktop.current.sample * 1000)
        else:
            self.timer.stop()

    @Slot()
    def sample(self) -> None:
        e = self.engine
        pools = e.findChildren(QThreadPool)
        workers = sum(p.activeThreadCount() for p in pools)
        watchers = sum(
            len(x.watcher.files()) + len(x.watcher.directories())
            for x in (e.live, e.tables)
        )
        views = sum(
            e.rootObjects()[0].findChild(QObject, name + "Plot") is not None
            for name in ("sales", "profile", "clean", "business", "table")
        )
        text = f"{workers} active pool workers  ·  {watchers} watched paths  ·  {views} chart views  ·  {int(time.monotonic() - self.started)}s uptime"
        try:
            p = self.process
            info = p.memory_info()
            children = p.children(recursive=True)
            child = sum(c.memory_info().rss for c in children)
            total = info.rss + child
            cpu = p.cpu_percent()
            private = size(info.private) if hasattr(info, "private") else "unavailable"
            text += (
                f"\nParent {size(info.rss)} working set / {private} private  ·  {len(children)} children {size(child)}  ·  summed {size(total)}  ·  parent CPU "
                + (f"{cpu}%" if self.history else "warming up")
            )
            self.history.append(round(total / 1048576, 1))
        except Exception:  # noqa: BLE001
            text += "  ·  process measurements unavailable"
        self.state.update(metrics=text, history=list(self.history))
        self.measured.emit()

    @Slot(bool)
    def refresh(self, deep: bool) -> None:
        if self.closed or self.state["busy"]:
            return
        token = self.identity()
        self.state.update(
            busy=True, message="Inspecting · earlier results remain cached", preview=""
        )
        self.changed.emit()

        def work():
            try:
                result = inspect(*token, deep)
            except Exception:  # noqa: BLE001
                result = None
            self.delivered.emit(token, result)

        self.pool.start(work)

    @Slot(object, object)
    def finish(self, token: tuple, result: dict | None) -> None:
        if self.closed:
            return
        self.state.update(
            busy=False,
            message="Inspection unavailable or dataset changed. Refresh.",
            checks=[],
            retired="",
        )
        if result and token == self.identity():
            self.cached = token
            self.state.update(result, message="")
            if result["deep"] and any(
                r["title"] == "Retail sources" and r["ok"] for r in result["checks"]
            ):
                self.state["verification"] = result["stamp"]
            if result["ready"]:
                self.state["last"] = result["stamp"]
        self.changed.emit()

    @Slot()
    def preview(self) -> None:
        """Freeze the exact allowlisted bytes shown before export."""
        if not self.state["checks"] or self.state["busy"]:
            return
        e = self.engine
        report = {
            k: self.state[k]
            for k in ("profile", "deep", "stamp", "ready", "metrics", "elapsed")
        }
        report["versions"] = {
            k: version(k)
            for k in (
                "datarefine",
                "PySide6",
                "pandas",
                "numpy",
                "psycopg2-binary",
                "SQLAlchemy",
            )
        }
        report.update(
            os=platform.system(),
            python=platform.python_version(),
            retailWatch=e.live.enabled,
            genericWatch=e.tables.model["watch"],
            checks={r["title"]: r["ok"] for r in self.state["checks"]},
        )
        self.state["preview"] = json.dumps(report, indent=2)
        self.changed.emit()

    @Slot(QUrl)
    def export(self, url: QUrl) -> None:
        try:
            check(url.isLocalFile() and not url.host() and self.state["preview"])
            path = Path(url.toLocalFile())
            check(destination(path, ".json") is None)
            write_file(path, None, self.state["preview"].encode(), Event(), ".json")
            self.state["message"] = "Diagnostic copy saved"
        except Exception:  # noqa: BLE001
            self.state["message"] = (
                "Choose a new local JSON filename outside the project"
            )
        self.changed.emit()

    @Slot()
    def shutdown(self) -> None:
        self.closed = True
        self.timer.stop()
        self.pool.waitForDone()
