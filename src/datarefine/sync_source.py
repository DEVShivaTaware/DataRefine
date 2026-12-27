"""Strict monitored CSV capture and conservative change planning."""

import csv
import hashlib
import json
import os
import re
import sqlite3
import time
from collections.abc import Callable, Iterator
from datetime import datetime
from itertools import zip_longest
from pathlib import Path

from datarefine.acquisition import sha256_file
from datarefine.validation import EXPECTED_COLUMNS, validate_input_file


class Unstable(ValueError):
    """The writer may still be active."""


class Unsupported(ValueError):
    """Only the eight-column retail contract is supported."""


def stamp(source: Path) -> tuple:
    """Stat only the fixed inbox entry and refuse redirection."""
    if (
        source.name != "retail.csv"
        or source.parent.name != "inbox"
        or source.resolve() != source.absolute()
    ):
        raise ValueError
    st = source.stat()
    if st.st_nlink != 1:
        raise ValueError
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def capture(
    source: Path,
    target: Path,
    limit: int,
    check: Callable,
    notice: Callable,
    interval: float = 1.0,
) -> dict:
    """Sample metadata around a streaming copy and independently verify both files."""
    notice("Waiting for stable source")
    first = stamp(source)
    time.sleep(interval)
    check()
    if stamp(source) != first or not first[2]:
        raise Unstable
    validate_input_file(source, source.parent, (".csv",), limit)
    notice("Capturing snapshot")
    start = time.monotonic()
    digest = hashlib.sha256()
    last = b""
    with source.open("rb") as src, target.open("xb") as dst:
        if os.fstat(src.fileno()).st_ino != first[1]:
            raise Unstable
        while chunk := src.read(1 << 20):
            check()
            if dst.tell() + len(chunk) > limit:
                raise Unstable
            digest.update(chunk)
            last = chunk[-1:]
            dst.write(chunk)
        dst.flush()
        os.fsync(dst.fileno())
    copied = time.monotonic()
    if last != b"\n" or stamp(source) != first or target.stat().st_size != first[2]:
        raise Unstable
    value = digest.hexdigest()
    if (
        sha256_file(target) != value
        or sha256_file(source) != value
        or stamp(source) != first
    ):
        raise Unstable
    return {
        "source": value,
        "capture_seconds": copied - start,
        "hash_seconds": time.monotonic() - copied,
    }


def records(path: Path) -> Iterator[list[str]]:
    """Parse logical CSV records, including embedded newlines and repeated keys."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if tuple(next(reader, [])) != EXPECTED_COLUMNS:
            raise Unsupported
        for row in reader:
            if len(row) != 8 or any("\0" in v or len(v) > 4096 for v in row):
                raise ValueError
            if not row[0].strip() or not row[1].strip() or not row[7].strip():
                raise ValueError
            if (
                not re.fullmatch(r"-?\d{1,10}", row[3])
                or not -(2**31) <= int(row[3]) < 2**31
            ):
                raise ValueError
            if not re.fullmatch(r"-?\d{1,15}(?:\.\d{1,3})?", row[5]):
                raise ValueError
            if not re.fullmatch(
                r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d{1,6})?", row[4]
            ):
                raise ValueError
            datetime.fromisoformat(row[4])
            yield row


def compare(old: Path | None, new: Path, check: Callable) -> dict:
    """Use a canonical prefix then a disk-backed multiset for ambiguous changes."""
    before = after = 0
    mismatch = False
    for i, (a, b) in enumerate(zip_longest(records(old) if old else (), records(new))):
        if i % 4096 == 0:
            check()
        before += a is not None
        after += b is not None
        if a is not None and a != b:
            mismatch = True
    if not after:
        raise ValueError
    facts = {"rows": after}
    if not old:
        return {**facts, "change": "Initial snapshot"}
    if not mismatch:
        return {
            **facts,
            "change": "Append only" if after > before else "Encoding or configuration",
            "added": after - before,
        }
    # No stable business key. Count equal rows with multiplicity, never infer updates by invoice.
    db = sqlite3.connect("")
    try:
        db.execute(
            "CREATE TABLE delta (digest BLOB PRIMARY KEY, n INTEGER) WITHOUT ROWID"
        )
        for p, sign in ((old, 1), (new, -1)):
            for i, row in enumerate(records(p)):
                if i % 4096 == 0:
                    check()
                key = hashlib.sha256(
                    json.dumps(row, separators=(",", ":")).encode()
                ).digest()
                db.execute(
                    "INSERT INTO delta VALUES (?,?) ON CONFLICT(digest) DO UPDATE SET n=n+excluded.n",
                    (key, sign),
                )
        missing, extra = db.execute(
            "SELECT sum(max(n,0)),sum(max(-n,0)) FROM delta"
        ).fetchone()
    finally:
        db.close()
    if not missing and not extra:
        change = "Reordered"
    elif not extra:
        prior = records(old)
        if all(any(candidate == row for candidate in prior) for row in records(new)):
            change = "Deleted records"
            facts["deleted"] = missing
        else:
            change = "Mixed changes"
    elif missing == before:
        change = "Complete replacement"
    elif before == after:
        change = "Modified or substituted records"
    else:
        change = "Mixed changes"
    return {**facts, "change": change}


def plan(identical: bool, configured: bool) -> tuple[str, str]:
    """Only identity reuse is proven equivalent to the complete retail pipeline."""
    if identical and configured:
        return "No operation", "Verified source and configuration match"
    if not configured:
        return "Full refresh", "New baseline or changed configuration"
    return (
        "Full refresh",
        "Line identities, IQR fences, description recovery and rankings can all change",
    )
