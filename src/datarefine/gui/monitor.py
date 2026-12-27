"""Qt coordinator for trusted CLI operations and bounded, sanitized events."""

from collections import deque
from pathlib import Path
from time import monotonic

from PySide6.QtCore import (
    Property,
    QObject,
    QProcess,
    QProcessEnvironment,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication

from datarefine.config import PROJECT_ROOT
from datarefine.pipeline_events import KEYS, LIMIT, OPS, Decoder, require
from datarefine.pipeline_models import STAGES
from datarefine.runtime import command

PURPOSES = (
    "Check Python, dependencies, storage and configuration.",
    "Verify workbook and CSV identity. A missing source may require acquisition.",
    "Validate CSV headers, structure and row count.",
    "Reconcile profile statistics, charts and interactive distributions.",
    "Flag duplicates, protect customer identities and preserve lineage.",
    "Reconcile retained rows and signed amounts.",
    "Check Docker, PostgreSQL health, roles and migrations.",
    "Stage and reconcile records in the loader transaction.",
    "Produce eight verified aggregate SQL results.",
    "Validate business charts and executive reports.",
    "Recheck source, reports, database identity and totals before publication.",
)
OUTPUTS = (
    "Environment prerequisites",
    "Workbook, CSV and dataset metadata",
    "Source checksum and validated row count",
    "Quality profile, distribution supplement and eight charts",
    "Processed and rejected files, operation log and duplicate comparison",
    "Independent audit and before/after reports",
    "Service health, database schema and role checks",
    "Database load summary and reconciliation",
    "Eight aggregate CSVs and SQL findings",
    "Chart manifest, three charts and executive PDF",
    "Cross-stage artifact identities and database totals",
)
RECOVERY = (
    "Run System Doctor and resolve blocked checks.",
    "Check source availability and recorded checksums. Never overwrite a changed source.",
    "Check the approved CSV schema, encoding and row count.",
    "Check the profile identity and available disk space.",
    "Review cleaning configuration and the loaded dataset identity before retrying.",
    "Review the cleaning audit and monetary reconciliation.",
    "Check Docker Desktop, PostgreSQL health and role configuration.",
    "Check load reconciliation and existing load identity before retrying.",
    "Check analyst access and SQL output checksums.",
    "Check chart dependencies and the analysis manifest.",
    "Inspect status and reconcile changed reports before retrying.",
)
LABELS = {
    "reused": "Cached",
    "validate": "Will validate",
    "reuse": "Reuse eligible",
    "execute": "Would execute",
    "locked": "Execution lock unavailable",
    "error": "Operation failed",
    "attention": "Blocked checks",
    "dry": "Dry run",
    "status": "Status",
    "doctor": "System doctor",
    "run": "Pipeline",
}
ERRORS = {"failed", "error", "locked", "blocked", "attention"}
WARN = {"warning", "cancelled", "execute"}


def label(key: str) -> str:
    """Map only validated codes to plain text."""
    return LABELS.get(key, key.capitalize())


class Monitor(QObject):
    """One process per request with an independent lifecycle and generation."""

    changed = Signal()
    published = Signal(str, str)

    def __init__(self, parent: QObject, root: Path):
        super().__init__(parent)
        self.root = root
        self.proc = None
        self.logs = deque(maxlen=160)
        self.truncated = False
        self.last = ""
        self.ready = "Unchecked"
        self.inspected = ""
        self.rows = []
        self.checks = []
        self.sync = False
        self.reset("")
        QGuiApplication.instance().aboutToQuit.connect(self.shutdown)

    def reset(self, op: str) -> None:
        """Clear only operation-local state."""
        self.decoder = Decoder(op)
        self.op = op
        self.pending = self.invalid = False
        self.tail = b""
        self.started = monotonic()
        self.duration = 0.0
        self.code = ""
        self.terminal = ""
        self.state = "Starting" if op else "Idle"
        self.active = ""
        self.details = ""
        self.stages = [
            {
                "key": s.key,
                "title": s.title,
                "depends": ", ".join(
                    STAGES[KEYS.index(k)].title for k in s.dependencies
                )
                or "None",
                "purpose": PURPOSES[i],
                "output": OUTPUTS[i],
                "state": "Pending",
                "seconds": 0,
                "records": 0,
                "help": RECOVERY[i],
            }
            for i, s in enumerate(STAGES)
        ]

    @Property("QVariantMap", notify=changed)
    def data(self) -> dict:
        """Return small Qt-owned presentation values only."""
        states = [s["state"] for s in self.stages]
        return {
            "stages": self.stages,
            "active": self.active,
            "run": self.decoder.run,
            "state": self.state,
            "op": self.op,
            "busy": self.proc is not None or self.sync,
            "pending": self.pending,
            "elapsed": self.elapsed(),
            "code": self.code,
            "details": self.details,
            "checks": self.checks,
            "ready": self.ready,
            "inspected": self.inspected,
            "history": self.rows,
            "last": self.last,
            "cached": states.count("Cached"),
            "completed": states.count("Completed"),
            "failed": states.count("Failed"),
            "logs": list(self.logs),
            "truncated": self.truncated,
        }

    @Slot(result=float)
    def elapsed(self) -> float:
        """Wall time includes interpreter startup and shutdown."""
        return monotonic() - self.started if self.proc else self.duration

    def log(self, at: str, stage: str, message: str, level: str = "Info") -> None:
        """Only program-generated messages may enter the log."""
        if len(self.logs) == self.logs.maxlen:
            self.truncated = True
        self.logs.append(
            {
                "stage": stage,
                "level": level,
                "line": f"{at[11:19]}   {level.upper()}   {stage}   {message}",
            }
        )

    @Slot(str)
    def request(self, op: str) -> None:
        """Use a fixed interpreter, fixed arguments and the application checkout."""
        if self.proc or self.sync or op not in OPS or self.root != PROJECT_ROOT:
            return
        self.reset(op)
        if op != "run":
            self.checks = []
            self.ready = "Checking"
            self.inspected = ""
        p = self.proc = QProcess(self)
        p.setWorkingDirectory(str(self.root))
        env = QProcessEnvironment.systemEnvironment()
        for key in env.keys():  # noqa: SIM118 - Qt exposes keys without iteration
            if key.upper().startswith("PYTHON"):
                env.remove(key)
        env.insert("PYTHONPATH", str(self.root / "src"))
        p.setProcessEnvironment(env)
        p.setStandardErrorFile(QProcess.nullDevice())
        p.readyReadStandardOutput.connect(self.read)
        p.finished.connect(self.finish)
        p.errorOccurred.connect(self.error)
        p.started.connect(self.started_process)
        self.changed.emit()
        program, *args = command(*OPS[op], "--events")
        p.start(program, args)

    @Slot()
    def started_process(self) -> None:
        """Deliver cancellation queued during process startup."""
        if self.pending and self.proc:
            self.proc.write(b"C")

    @Slot()
    def cancel(self) -> None:
        """Request a stop at a safe boundary. Never terminate a writer."""
        if self.proc and self.op == "run" and not self.pending and not self.terminal:
            self.pending = True
            from datarefine.pipeline import utc_now

            self.log(utc_now(), "Pipeline", "Cancellation requested", "Warning")
            self.details = "Cancellation requested. Waiting for a safe stage boundary."
            if self.proc.state() == QProcess.Running:
                self.proc.write(b"C")
            self.changed.emit()

    @Slot()
    def read(self) -> None:
        """Bound individual frames and drain even a rejected child stream."""
        p = self.proc
        if not p or self.sender() not in (None, p):
            return
        while p.bytesAvailable():
            block = bytes(p.read(8192))
            if self.invalid:
                continue
            try:
                *lines, self.tail = (self.tail + block).split(b"\n")
                require(len(self.tail) <= LIMIT)
                for line in lines:
                    self.apply(self.decoder.accept(line))
            except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
                self.invalid = True
                self.tail = b""
                self.cancel()
                self.state = "Invalid event stream"
        self.changed.emit()

    def apply(self, e: dict) -> None:
        """Project validated status codes without rendering arbitrary child output."""
        k, key, s = e["kind"], e["key"], e["state"]
        name = label(self.op)
        message = label(s)
        if k == "history":
            row = e["record"]
            self.rows = sorted(
                [row, *[r for r in self.rows if r["id"] != row["id"]]],
                key=lambda r: r["end"],
                reverse=True,
            )[:20]
            self.last = next(
                (
                    r["end"][:19].replace("T", " ") + " UTC"
                    for r in self.rows
                    if r["verified"]
                ),
                "",
            )
            return
        if k == "start":
            self.state = "Running" if s == "run" else "Inspecting"
            if s == "run":
                self.ready = "In progress"
            message = "Started"
        if k == "check":
            self.checks.append({"name": key, "state": s})
            name = key
        if k in ("stage", "plan"):
            item = self.stages[KEYS.index(key)]
            item.update(state=message, seconds=e["duration"], records=e["rows"])
            name = item["title"]
            self.active = name if s == "running" else ""
            if s == "failed":
                self.details = name + " failed. " + item["help"]
            if s == "blocked" and k == "plan":
                self.details = name + " blocked. " + item["help"]
            if k == "stage" and s in ("completed", "reused", "failed"):
                message += f" in {e['duration']:.3f}s"
        if k == "end":
            if self.op != "run" and s in ("completed", "attention"):
                self.inspected = e["at"][:19].replace("T", " ") + " UTC"
            self.terminal = s
            self.state = "Finishing"
        self.log(
            e["at"],
            name,
            message,
            "Error" if s in ERRORS else "Warning" if s in WARN else "Info",
        )

    def error(self, reason: QProcess.ProcessError) -> None:
        """A failed start does not produce a finished signal."""
        if reason == QProcess.FailedToStart and self.sender() == self.proc:
            self.finish(-1, QProcess.CrashExit)

    def finish(self, code: int, status: QProcess.ExitStatus) -> None:
        """Require both a valid terminal event and a matching process exit."""
        if not self.proc or self.sender() not in (None, self.proc):
            return
        self.read()
        self.duration = self.elapsed()
        self.proc.deleteLater()
        self.proc = None
        self.pending = False
        self.active = ""
        self.code = str(code)
        expected = {"completed": 0, "cancelled": 130}.get(self.terminal, 1)
        if code == -1 and not self.decoder.seq:
            self.state = "Startup failed"
        elif status != QProcess.NormalExit:
            self.state = "Unexpected termination"
        elif self.invalid or self.tail or not self.decoder.done or code != expected:
            self.state = "Invalid event stream"
        else:
            self.state = label(self.terminal)
            if self.op != "run" and self.terminal in ("completed", "attention"):
                self.state = (
                    {
                        "doctor": "Doctor complete",
                        "dry": "Dry run complete",
                        "status": "Status checked",
                    }[self.op]
                    if code == 0
                    else "Blocked checks"
                )
                self.ready = (
                    "Review"
                    if code
                    or any(x["state"] != "passed" for x in self.checks)
                    or any(s["state"] == "Would execute" for s in self.stages)
                    else "Ready"
                )
            if self.terminal == "locked":
                self.details = (
                    "Wait for the active operation. Do not remove the lock file."
                )
            if self.terminal == "cancelled":
                self.ready = "Recheck"
                self.details = "Stopped at a safe boundary. Previous results retained."
            if (
                self.terminal == "completed"
                and self.op == "run"
                and self.rows
                and self.rows[0]["id"] == self.decoder.run
            ):
                self.sync = True
                self.details = "Verifying the published dashboard snapshot…"
                self.published.emit(self.decoder.run, self.rows[0]["source"])
            elif self.terminal == "completed" and self.op == "run":
                self.state = "Unverified publication"
        if self.state in (
            "Startup failed",
            "Unexpected termination",
            "Invalid event stream",
            "Operation failed",
            "Unverified publication",
            "Execution lock unavailable",
        ):
            self.ready = "Unavailable"
            self.details = (
                "Inspect System Doctor and status before retrying."
                if self.terminal != "locked"
                else self.details
            )
            for item in self.stages:
                if item["state"] == "Running":
                    item["state"] = "Unconfirmed"
        if self.state == "Failed":
            self.ready = "Review"
        if self.state == "Blocked checks" and not self.details:
            self.details = "Resolve blocked readiness checks before running."
        self.changed.emit()

    @Slot()
    def shutdown(self) -> None:
        """On forced app exit drain the child through normal stage cleanup."""
        if self.proc:
            self.cancel()
            self.proc.waitForFinished(-1)
