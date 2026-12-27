"""Windows GUI stability benchmark. Run from the development checkout."""

import csv
import gc
import runpy
import statistics
import sys
import tempfile
import time
import tracemalloc
import weakref
from collections.abc import Iterator
from pathlib import Path

import psutil
from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtQuick import QQuickWindow

from datarefine.config import PROJECT_ROOT as ROOT
from datarefine.gui import application as gui
from datarefine.gui.business_views import Business
from datarefine.gui.profile_controller import ProfileTask
from datarefine.pipeline_publication import checked

CLOCK = time.monotonic
PLOTS = ("salesPlot", "profilePlot", "cleanPlot", "businessPlot")


def main() -> int:
    """Drive the real event loop, using disposable copies for every analytic refresh."""
    with tempfile.TemporaryDirectory() as temp:
        copies = [Path(temp) / name for name in ("original", "changed")]
        fixture = runpy.run_path(str(ROOT / "tests/gui/test_business.py"))
        for path in copies:
            fixture["copy_reports"](path)
        fixture["second_generation"](copies[1])
        gui.QtWebEngineQuick.initialize()
        app = gui.QGuiApplication([])
        engine = gui.create_window(ROOT)
        window = engine.rootObjects()[0]
        assert isinstance(window, QQuickWindow)
        if "--background" in sys.argv:
            # Keep a native, shown Qt surface away from normal desktop interaction.
            window.setFlag(Qt.Tool, True)
            window.setFlag(Qt.WindowDoesNotAcceptFocus, True)
            window.setPosition(-20000, -20000)
            window.show()
        output = checked(ROOT, f"logs/gui-memory-{time.time_ns()}.csv")
        print(output.name, flush=True)
        with output.open("x", newline="", encoding="utf8") as stream:
            bench = Benchmark(engine, window, stream, copies)
            iterator = bench.steps()
            timer = QTimer()
            timer.setSingleShot(True)
            timer.setTimerType(Qt.PreciseTimer)

            def advance(
                iterator: Iterator[int] = iterator, window: QQuickWindow = window
            ) -> None:
                try:
                    delay = next(iterator)
                except StopIteration:
                    window.close()
                except Exception:  # noqa: BLE001 - terminate benchmark on callback failure
                    import traceback

                    traceback.print_exc()
                    app.exit(1)
                else:
                    timer.start(delay)

            timer.timeout.connect(advance)
            timer.start(100)
            code = app.exec()
            bench.sample("shutdown", 0)
            assert not bench.workers()
            tracemalloc.stop()
            complete = bench.complete and not window.isVisible()
            timer.timeout.disconnect(advance)
            del advance, iterator, bench, window, engine
            return code or int(not complete)


class Benchmark:
    """Observe allocation domains without retaining obsolete models."""

    def __init__(
        self, engine: QObject, window: QQuickWindow, stream: object, copies: list[Path]
    ):
        self.e = engine
        self.w = window
        self.view = window.findChild(QObject, "businessPage")
        self.stream = stream
        self.writer = None
        self.copies = copies
        self.proc = psutil.Process()
        self.start = CLOCK()
        self.models = weakref.WeakValueDictionary()
        self.latencies = []
        self.replies = 0
        self.complete = False
        self.first_plots = []
        engine.analytics.result.connect(self.received)

    def received(self, data: dict, error: str) -> None:
        """Count exact deliveries with no captured data references."""
        self.replies += 1
        self.models[self.replies] = self.e.analytics.current

    def workers(self) -> int:
        """Count running tasks across all application worker pools."""
        e = self.e
        return (
            sum(
                p.pool.activeThreadCount()
                for p in (e.analytics, e.profiles, e.cleaning, e.controller, e.explorer)
            )
            + e.explorer.writer.activeThreadCount()
        )

    def sample(self, phase: str, cycle: int, refresh_ms: float = 0) -> None:
        """Store anonymous process counters and native object observations."""
        mem = self.proc.memory_info()
        children = []
        for process in self.proc.children(recursive=True):
            try:
                info = process.memory_info()
                children.append((process.pid, info.rss, info.private))
            except psutil.NoSuchProcess:
                continue
        objects = gc.get_objects()
        tracked = tracemalloc.get_traced_memory()[0]
        plots = [self.w.findChild(QObject, n) for n in PLOTS]
        if not self.first_plots and all(plots):
            self.first_plots = plots
        row = {
            "seconds": round(CLOCK() - self.start, 3),
            "phase": phase,
            "cycle": cycle,
            "reduced": int(self.w.property("reduced")),
            "rss": mem.rss,
            "private": mem.private,
            "children": sum(x[1] for x in children),
            "child_private": sum(x[2] for x in children),
            "tree": mem.rss + sum(x[1] for x in children),
            "child_pids": " ".join(str(x[0]) for x in children),
            "python": tracked,
            "objects": len(self.w.findChildren(QObject)),
            "threads": self.proc.num_threads(),
            "workers": self.workers(),
            "plots": sum(x is not None for x in plots),
            "same_plots": int(plots == self.first_plots),
            "snapshots": sum(type(x) is Business for x in objects),
            "live_models": len(self.models),
            "tasks": sum(type(x) is ProfileTask for x in objects),
            "replies": self.replies,
            "refresh_ms": round(refresh_ms, 2),
            "switch_ms": round(statistics.median(self.latencies), 3)
            if self.latencies
            else 0,
        }
        self.latencies.clear()
        if not self.writer:
            self.writer = csv.DictWriter(self.stream, fieldnames=list(row))
            self.writer.writeheader()
        self.writer.writerow(row)
        self.stream.flush()

    def visit(self, index: int) -> None:
        """Record synchronous route dispatch separately from rendering."""
        start = CLOCK()
        self.w.setProperty("page", index)
        self.latencies.append(1000 * (CLOCK() - start))

    def cycles(
        self, phase: str, routes: tuple, count: int, delay: int
    ) -> Iterator[int]:
        """Allow deferred Qt destruction between every navigation."""
        for i in range(count):
            for route in routes:
                self.visit(route)
                yield delay
            self.sample(phase, i + 1)
        yield 2000
        self.sample(phase + "-settled", count)

    def steps(self) -> Iterator[int]:
        """Run for at least thirty minutes after initialization and warm-up."""
        self.w.setProperty("reduced", True)
        for index in range(9):
            self.visit(index)
            yield 800
        while self.workers() or self.e.monitor.proc or self.e.analytics.busy:
            yield 200
        assert self.e.monitor.ready == "Ready" and self.e.analytics.current
        yield from self.cycles("warmup", tuple(range(9)), 3, 400)
        assert len(self.first_plots) == 4
        assert self.w.isVisible()
        tracemalloc.start()
        begin = CLOCK()
        for i in range(7):
            self.sample("idle", i)
            yield 5000
        for index in range(9):
            yield from self.cycles(f"page-{index}", (9, index), 5, 350)
        yield from self.cycles("business", (5, 6, 7, 8), 100, 420)
        yield from self.cycles("full", tuple(range(9)), 50, 410)
        self.w.setProperty("reduced", False)
        yield from self.cycles("animated", (5, 6, 7, 8), 12, 1300)
        self.visit(6)
        for i in range(30):
            self.view.change(i % 3)
            yield 1050
            self.sample("chart", i + 1)
        self.view.change(0)
        for i in range(60):
            self.view.setProperty("query", "mug" if i % 2 else "")
            self.view.setProperty("sortKey", i % 3)
            self.view.setProperty("descending", bool(i % 2))
            self.view.applyView(False)
            yield 300
            self.sample("table", i + 1)
        self.visit(7)
        yield 1500
        provider = self.e.analytics
        for i in range(120):
            phase = "same" if i < 20 else "changed"
            provider.root = self.copies[0 if i < 20 else (i + 1) % 2]
            prior = provider.current.info["identity"]
            before = self.replies
            start = CLOCK()
            self.view.refresh()
            while provider.busy:
                yield 30
            ms = (CLOCK() - start) * 1000
            assert not provider.stale and self.replies == before + 1
            assert (prior != provider.current.info["identity"]) == (i >= 20)
            yield 300
            self.sample(phase, i + 1 if i < 20 else i - 19, ms)
        provider.root = ROOT
        self.w.setProperty("reduced", True)
        while CLOCK() - begin < 1770:
            yield from self.cycles("endurance", tuple(range(9)), 5, 540)
        for i in range(7):
            yield 5000
            self.sample("settle", i)
        assert CLOCK() - begin >= 1800
        self.complete = True


if __name__ == "__main__":
    sys.exit(main())
