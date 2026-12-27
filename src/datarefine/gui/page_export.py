"""Atomic CSV export of bounded approved rows outside the checkout."""

import csv
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from threading import Event

from datarefine.config import PROJECT_ROOT
from datarefine.gui.explore import FIELDS, FLAGS, Page, display


def destination(path: Path, extension: str = ".csv") -> os.stat_result | None:
    """Reject links, protected data, network shares and alternate streams."""
    if (
        not path.is_absolute()
        or path.anchor.startswith(("//", "\\\\"))
        or ":" in str(path)[len(path.drive) :]
        or ".." in path.parts
        or extension not in (".csv", ".md", ".json", ".png", ".pdf")
        or path.suffix.lower() != extension
        or not path.parent.is_dir()
        or path.resolve().is_relative_to(PROJECT_ROOT.resolve())
        or any(
            p.is_symlink() or getattr(p, "is_junction", lambda: False)()
            for p in (path, *path.parents)
        )
    ):
        raise ValueError
    if path.exists():
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError
        return path.stat()
    return None


def safe_text(value: str) -> str:
    """Neutralize spreadsheet commands only in textual fields."""
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(
        ("=", "+", "-", "@")
    ):
        return "'" + value
    return value


def save_page(
    page: Page,
    path: Path,
    expected: os.stat_result | None,
    stop: Event,
    progress: Callable[[int], None],
) -> None:
    """Publish after a complete write, preserving previous content on cancellation."""
    if (
        not 1 <= len(page.rows) <= min(100, page.request.size)
        or destination(path) != expected
    ):
        raise ValueError
    rows = []
    for row in page.rows:
        cells = display(row)
        rows.append(
            [
                *(
                    safe_text(x) if j in (0, 1, 2, 7, 8) else x
                    for j, x in enumerate(cells)
                ),
                *row[10:],
            ]
        )
    publish_csv(
        [*(x[2:] for x in FIELDS), *FLAGS], rows, path, expected, stop, progress
    )


def publish_csv(
    headers: list,
    rows: list,
    path: Path,
    expected: os.stat_result | None,
    stop: Event,
    progress: Callable[[int], None],
) -> None:
    """Publish a prepared bounded CSV with shared destination and cancellation checks."""
    if not 1 <= len(rows) <= 100 or destination(path) != expected:
        raise ValueError
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False
        ) as stream:
            tmp = Path(stream.name)
            writer = csv.writer(stream)
            writer.writerow(headers)
            for i, row in enumerate(rows, 1):
                if stop.is_set():
                    raise InterruptedError
                writer.writerow(row)
                progress(i)
        if destination(path) != expected:
            raise ValueError
        if stop.is_set():
            raise InterruptedError
        if expected is None:
            os.link(tmp, path)
        else:
            os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
