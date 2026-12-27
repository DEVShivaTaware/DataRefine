"""Exercise the native GUI against disposable retail copies with explicit consent."""

import csv
import json
import re
import secrets
import shutil
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import psutil
from PySide6.QtCore import QObject, QTimer
from PySide6.QtQuick import QQuickWindow

from datarefine.gui import application as gui
from datarefine.pipeline import pipeline_lock
from datarefine.pipeline_publication import checked
from datarefine.sync_engine import require
from datarefine.sync_store import dispose, read_state, write_state

clock = time.monotonic
ROOT = gui.PROJECT_ROOT


def sample(window: QQuickWindow, e: QObject) -> list:
    """Capture only process counters and lifecycle evidence."""
    p = psutil.Process()
    m = p.memory_info()
    children = [c.memory_info() for c in p.children(recursive=True)]
    child = sum(x.rss for x in children)
    workers = sum(
        x.pool.activeThreadCount()
        for x in (
            e.catalog,
            e.library,
            e.explorer,
            e.live,
            e.profiles,
            e.cleaning,
            e.analytics,
            e.controller,
        )
    )
    return [
        *[
            round(x / 1048576, 2)
            for x in (
                m.rss,
                m.private,
                child,
                sum(x.private for x in children),
                child + m.rss,
            )
        ],
        workers,
        sum(
            bool(window.findChild(QObject, name))
            for name in ("salesPlot", "profilePlot", "cleanPlot", "businessPlot")
        ),
        len(e.live.watcher.files()),
        len(e.live.watcher.directories()),
    ]


def retire_demo(home: Path) -> None:
    """Remove only identified demonstration generations after all readers exit."""
    require(
        home.resolve() == home
        and home.parent == ROOT / "logs"
        and re.fullmatch("retail-demo-[a-f0-9]{8}", home.name)
    )
    with pipeline_lock(home):
        state = read_state(home)
        for slot in ("pending", "retired", "previous", "active"):
            key = (
                state[slot]
                if isinstance(state[slot], str)
                else state[slot].get("id", "")
            )
            if not key:
                continue
            if slot in ("previous", "active"):
                state[slot] = {}
                state["retired"] = key
                write_state(home, state)
                slot = "retired"
            dispose(home, key)
            state[slot] = ""
            write_state(home, state)
        require(
            all(
                p.name in {"logs", "workspace.key", "inbox", "state.json"}
                for p in home.iterdir()
            )
        )
        require(all(p.name == "pipeline.lock" for p in checked(home, "logs").iterdir()))
        require(
            all(
                p.name in {"retail.csv", "retail.tmp"}
                for p in checked(home, "inbox").iterdir()
            )
        )
    shutil.rmtree(home)


def main() -> int:
    """Require an explicit isolated demonstration flag before any file change."""
    if sys.argv[1:] != ["--confirm-isolated"]:
        return 2
    home = checked(ROOT, "logs/retail-demo-" + secrets.token_hex(4))
    home.mkdir()
    (home / "inbox").mkdir()
    out = checked(ROOT, "logs/sync-evidence-" + home.name[-8:])
    out.mkdir()
    print(out.name, flush=True)
    # A pre-capture journal simulates a previously interrupted attempt.
    initial = read_state(home)
    initial["pending"] = secrets.token_hex(16)
    write_state(home, initial)
    src = home / "inbox/retail.csv"
    with (ROOT / "data/raw/online_retail_ii.csv").open(
        encoding="utf-8-sig", newline=""
    ) as f:
        rows = [r for i, r in enumerate(csv.reader(f)) if i % 40 == 0]

    def save() -> None:
        temp = src.with_suffix(".tmp")
        with temp.open("w", encoding="utf8", newline="") as stream:
            csv.writer(stream).writerows(rows)
        temp.replace(src)

    save()
    gui.QtWebEngineQuick.initialize()
    app = gui.QGuiApplication([])
    e = gui.create_window(ROOT, home)
    w = e.rootObjects()[0]
    require(isinstance(w, QQuickWindow))
    live = e.live
    results = []
    samples = []
    t = clock()
    seen = set()

    def shot(name: str) -> None:
        require(w.grabWindow().save(str(out / (name + ".png"))))

    def change() -> None:
        status = live.state
        print(round(clock() - t, 3), status, live.pending, flush=True)
        if w.property("page") != 4:
            return
        name = {
            "Waiting for stable source": "stable",
            "Change detected": "detected",
            "Synchronizing PostgreSQL": "postgres",
            "Regenerating analytics": "analytics",
            "Verifying generation": "verifying",
            "Processing • cleaning": "processing",
            "Append only • Full refresh": "append-plan",
            "Modified or substituted records • Full refresh": "modify-plan",
            "Deleted records • Full refresh": "delete-plan",
        }.get(status)
        if name and (name not in seen or name == "stable"):
            seen.add(name)
            QTimer.singleShot(50, lambda: shot(name))

    live.changed.connect(change)

    def until(test, limit: int = 240) -> Iterator[int]:
        start = clock()
        while not test():
            require(clock() - start < limit)
            yield 60

    def ready(label: str) -> Iterator[int]:
        yield from until(lambda: live.busy)
        yield from until(lambda: not live.busy)
        require(live.state == "Updated")
        begin = clock()
        w.setProperty("page", 0)
        yield from until(
            lambda: (
                w.property("rendered")
                and e.explorer.page
                and e.explorer.page.run == live.active["load"]
            )
        )
        yield 1250
        shot(label + "-kpi")
        state = read_state(home)["active"]
        require(
            state["id"] == live.active["id"]
            and e.library.state["version"] == state["manifest"]
            and e.catalog.state["load"] == state["load"]
        )
        result = {
            **state,
            "kpi": w.property("snapshot")["values"],
            "bytes": sum(
                p.stat().st_size for p in e.library.root.rglob("*") if p.is_file()
            ),
            "observed": clock() - begin,
        }
        results.append(result)
        print(label, result["rows"], result["signed"], flush=True)
        (out / "measurements.json").write_text(json.dumps(results, indent=2))
        w.setProperty("page", 4)
        yield 350
        shot(label + "-published")

    def steps() -> Iterator[int]:
        yield from until(lambda: not live.busy and not e.controller.busy)
        w.setProperty("page", 4)
        yield from until(lambda: not e.monitor.proc)
        yield 500
        shot("disabled")
        shot("recovery")
        live.watch(True)
        yield 350
        shot("enabled")
        yield from ready("baseline")
        for page in range(11):
            w.setProperty("page", page)
            yield 640
        w.setProperty("page", 4)
        yield 450
        added = next(
            r.copy()
            for r in rows[1:]
            if r[0].isdigit() and r[1].isdigit() and r[2] and r[6] and float(r[5]) > 0
        )
        added[3] = "240"
        added[5] = "75.125"
        rows.append(added)
        with src.open("a", encoding="utf8", newline="") as f:
            csv.writer(f).writerow(added)
        yield from ready("append")
        for page in (1, 2, 3, 5, 6, 7, 8, 9, 10):
            w.setProperty("page", page)
            yield 1150
            shot("updated-" + str(page))
        w.setProperty("page", 4)
        added[3] = "170"
        save()
        yield from ready("modify")
        rows.pop()
        save()
        yield from until(lambda: live.state == "Processing • cleaning")
        src.write_bytes(b"Unsupported,header\n")
        yield from until(lambda: live.pending)
        yield 250
        shot("pending")
        yield from ready("delete")
        yield from until(lambda: live.state == "Unsupported schema")
        yield 350
        shot("invalid")
        require(live.active == read_state(home)["active"])
        w.setProperty("page", 0)
        yield 500
        shot("retained")
        w.setProperty("page", 4)
        save()
        yield from until(lambda: live.state == "Unchanged")
        yield 500
        shot("restored")
        rows.append(added)
        save()
        yield from until(lambda: live.state == "Processing • profiling")
        live.cancel()
        yield from until(lambda: live.state == "Cancelled")
        yield 500
        shot("cancelled")
        w.findChild(QObject, "syncPanel").setProperty("expanded", True)
        yield 400
        shot("history")
        require(live.active["id"] == results[-1]["id"])
        w.setProperty("reduced", True)
        w.resize(760, 570)
        yield 450
        shot("compact")
        w.resize(1250, 830)
        yield 400
        shot("reduced")
        rows.pop()
        save()
        yield from until(lambda: live.busy)
        yield from until(lambda: not live.busy)
        require(live.state == "Unchanged")
        proc = psutil.Process()
        proc.cpu_percent()
        yield 10000
        print("idle CPU", proc.cpu_percent(), flush=True)
        for cycle in range(65):
            for page in range(11):
                w.setProperty("page", page)
                yield 220
            samples.append(sample(w, e))
            if cycle % 5 == 0:
                print("memory", cycle, samples[-1], flush=True)
            (out / "samples.json").write_text(json.dumps(samples))
        live.watch(False)
        require(not live.watcher.files() and not live.watcher.directories())
        print("complete", round(clock() - t, 3), flush=True)
        w.close()

    iterator = steps()
    timer = QTimer()
    timer.setSingleShot(True)

    def advance() -> None:
        try:
            timer.start(next(iterator))
        except StopIteration:
            return
        except Exception:  # noqa: BLE001 - exit the isolated harness on failure
            import traceback

            traceback.print_exc()
            app.exit(1)

    timer.timeout.connect(advance)
    timer.start(100)
    code = app.exec()
    retire_demo(home)
    return code


if __name__ == "__main__":
    sys.exit(main())
