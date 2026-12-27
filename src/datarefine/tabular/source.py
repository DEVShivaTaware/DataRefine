"""Bounded local import, workbook inspection and deterministic parsing."""

import csv
import re
import shutil
import time
import zipfile
from collections.abc import Callable, Iterator
from datetime import date, datetime
from decimal import Decimal
from itertools import islice
from pathlib import Path
from xml.etree import ElementTree

from datarefine.acquisition import sha256_file

from . import GENERIC, check

MAX = 32 << 20
TYPES = [
    "Integer",
    "Decimal",
    "Float",
    "Boolean",
    "Date",
    "Datetime",
    "Category",
    "Text",
    "Identifier",
    "Mixed",
    "Unknown",
]
ROLES = [
    "Measure",
    "Currency",
    "Category",
    "Text",
    "Time",
    "Identifier",
    "Sensitive",
    "Excluded",
]
POLICIES = [
    "Preserve",
    "Trim",
    "Casefold",
    "Fill constant",
    "Quarantine invalid",
    "Quarantine missing",
]
OPTIONS = {
    "header": 1,
    "delimiter": "Auto",
    "encoding": "utf-8-sig",
    "quote": '"',
    "escape": "",
    "decimal": ".",
    "thousands": "",
    "tokens": "",
    "date": "ISO",
    "sheet": 0,
}


def identity(p: Path) -> tuple:
    """Reject redirected, alternate stream, network and hard-linked files."""
    check(
        p.is_absolute()
        and not str(p).startswith("\\\\")
        and ".." not in p.parts
        and ":" not in str(p)[len(p.anchor) :]
        and p.suffix.lower()[1:] in GENERIC.formats,
        "Select a local CSV or XLSX",
    )
    check(
        all(
            not x.is_symlink() and not getattr(x, "is_junction", lambda: False)()
            for x in (p, *p.parents)
        )
        and p.resolve() == p,
        "Linked paths are unsupported",
    )
    s = p.stat()
    check(
        p.is_file() and s.st_nlink == 1 and 0 < s.st_size <= MAX,
        "Empty, linked or oversized file (32 MiB limit)",
    )
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def capture(p: Path, dest: Path, delay: float = 0.7) -> str:
    """Verify a stable, exclusive copy before parsing."""
    before = identity(p)
    check(
        shutil.disk_usage(dest.parent).free > max(512 << 20, 6 * before[2]),
        "Insufficient disk space",
    )
    time.sleep(delay)
    check(identity(p) == before, "Source still changing")
    with p.open("rb") as inp, dest.open("xb") as out:
        while chunk := inp.read(1 << 20):
            check(out.tell() + len(chunk) <= MAX)
            out.write(chunk)
    digest = sha256_file(dest)
    check(
        identity(p) == before and sha256_file(p) == digest and identity(p) == before,
        "Source changed during copy",
    )
    return digest


def inspect_book(p: Path) -> None:
    """Bound expanded package size and disallow active workbook content."""
    with zipfile.ZipFile(p) as book:
        members = book.infolist()
        check(
            len(members) <= 1000
            and len(set(book.namelist())) == len(members)
            and sum(x.file_size for x in members) <= 64 << 20,
            "Workbook expansion limit",
        )
        for x in members:
            name = x.filename.lower()
            check(
                not x.flag_bits & 1
                and x.file_size <= 32 << 20
                and x.file_size <= max(65536, x.compress_size * 300)
                and not any(
                    k in name
                    for k in (
                        "..",
                        "\\",
                        "vba",
                        "activex",
                        "embeddings",
                        "externallinks",
                        ".bin",
                    )
                ),
                "Unsupported workbook content",
            )
            data = book.read(x).replace(b"\x00", b"").lower()
            check(
                not any(
                    k in data
                    for k in (
                        b"<!doctype",
                        b"<!entity",
                        b"macroenabled",
                        b"macrosheet",
                        b"vbaproject",
                        b'targetmode="external"',
                    )
                ),
                "Active workbook content rejected",
            )
            if name.endswith(".rels"):
                check(x.file_size <= 1 << 20, "Oversized workbook relationships")
                try:
                    links = ElementTree.fromstring(book.read(x))
                except ElementTree.ParseError as exc:
                    raise ValueError("Invalid workbook relationships") from exc
                for link in links:
                    target = link.get("Target", "").strip()
                    check(
                        link.get("TargetMode", "Internal").strip().lower() == "internal"
                        and target
                        and not target.startswith("//")
                        and ":" not in target,
                        "Active workbook content rejected",
                    )


def stream(p: Path, o: dict, info: dict) -> Iterator[list]:
    """Yield logical records without implicit typing or dropped rows."""
    if p.suffix.lower() == ".xlsx":
        import openpyxl

        inspect_book(p)
        book = openpyxl.load_workbook(
            p, read_only=True, data_only=False, keep_links=False
        )
        try:
            sheets = [s for s in book.worksheets if s.sheet_state == "visible"]
            info["sheets"] = [
                f"{s.title}  ({s.max_row or '?'} × {s.max_column or '?'})"
                for s in sheets
            ]
            if o["sheet"] == -1:
                return
            check(0 <= o["sheet"] < len(sheets), "Select a visible sheet")
            s = sheets[o["sheet"]]
            info["worksheet"] = s.title
            check(
                (s.max_column or 0) <= 80 and (s.max_row or 0) <= 200101,
                "Workbook dimensions exceed limits",
            )
            s.reset_dimensions()
            for row in s.iter_rows():
                check(
                    all(cell.data_type not in ("f", "e") for cell in row),
                    "Formula or error cell found. Supply a values-only worksheet.",
                )
                yield [c.value for c in row]
        finally:
            book.close()
    else:
        check(o["encoding"] in ("utf-8-sig", "utf-8", "cp1252", "latin-1"))
        with p.open(encoding=o["encoding"], errors="strict", newline="") as f:
            sep = o["delimiter"]
            if sep == "Auto":
                sample = f.read(16384)
                f.seek(0)
                try:
                    sep = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
                except csv.Error:
                    sep = ","
                o["delimiter"] = sep
            check(
                sep in [",", ";", "\t", "|"]
                and o["quote"] in ['"', "'", ""]
                and o["escape"] in ["", "\\"]
            )
            yield from csv.reader(
                f,
                delimiter=sep,
                quotechar=o["quote"] or None,
                escapechar=o["escape"] or None,
                strict=True,
            )


def read(
    p: Path, settings: dict, preview: bool, tick: Callable = lambda: None
) -> tuple:
    """Bound rows, columns and total cells. Duplicate headers retain ordinal identity."""
    o = {**OPTIONS, **settings}
    check(
        set(o) == set(OPTIONS)
        and 1 <= o["header"] <= 100
        and o["date"] in ["ISO", "DMY", "MDY"]
        and o["decimal"] in [".", ","]
        and o["thousands"] in ["", ",", ".", " "]
        and o["decimal"] != o["thousands"]
        and len(o["tokens"]) <= 256
    )
    info = {
        "sheets": [],
        "worksheet": "",
        "format": p.suffix[1:].lower(),
        "bytes": p.stat().st_size,
    }
    source = stream(p, o, info)
    rows = []
    try:
        headers = next(islice(source, o["header"] - 1, None), [])
        labels = [str(x) if x is not None else "" for x in headers]
        n = len(labels)
        check(
            1 <= n <= 80
            and all(
                len(x) <= 100 and x.strip() and not re.search(r"[\x00-\x1f]", x)
                for x in labels
            ),
            "Expected 1–80 named columns",
        )
        for i, row in enumerate(islice(source, 201 if preview else 200001)):
            if not i % 512:
                tick()
            if info["format"] == "xlsx":
                row.extend([None] * (n - len(row)))
            check(
                len(row) == n, "Inconsistent field count at data record " + str(i + 1)
            )
            check(i < 200000 and (i + 1) * n <= 1200000, "Row or cell budget exceeded")
            check(
                all(
                    len(str(x)) <= 4096
                    and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", str(x))
                    for x in row
                ),
                "Unsupported cell content",
            )
            rows.append(row)
        check(rows, "No data records")
    finally:
        source.close()
    info.update(
        labels=labels,
        duplicateHeaders=n - len(set(labels)),
        options=o,
        sampled=preview and len(rows) > 200,
    )
    return info, rows[:200] if preview else rows


def missing(x: object, o: dict) -> str:
    """Distinguish workbook nulls, empty fields and explicit missing tokens."""
    if x is None:
        return "null"
    if x == "":
        return "empty"
    return "token" if str(x) in o["tokens"].split("|") else ""


def parse(x: object, kind: str, o: dict) -> object:
    """Strict conversion with bounded numeric magnitude and precision."""
    s = str(x)
    if kind in TYPES[:3]:
        if not isinstance(x, str):
            v = s
        else:
            sep = o["thousands"]
            if sep and sep in s:
                check(
                    re.fullmatch(
                        r"[+-]?\d{1,3}(?:"
                        + re.escape(sep)
                        + r"\d{3})+(?:"
                        + re.escape(o["decimal"])
                        + r"\d+)?",
                        s,
                    )
                )
                s = s.replace(sep, "")
            if o["decimal"] == ",":
                check("." not in s)
            v = s.replace(o["decimal"], ".")
        check(
            len(v) <= 64
            and re.fullmatch(
                r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?", v
            )
        )
        d = Decimal(v)
        check(
            d.adjusted() <= 35
            and d.as_tuple().exponent >= -24
            and (kind != "Integer" or d == d.to_integral_value())
        )
        return Decimal(format(d, "f"))
    if kind == "Boolean":
        check(s.lower() in ("true", "false", "yes", "no"))
        return s.lower() in ("true", "yes")
    if kind in ("Date", "Datetime"):
        if isinstance(x, datetime):
            dt = x
        elif isinstance(x, date):
            dt = datetime.combine(x, datetime.min.time())
        elif "/" in s and o["date"] != "ISO":
            dt = datetime.strptime(s, "%d/%m/%Y" if o["date"] == "DMY" else "%m/%d/%Y")
        else:
            check(re.match(r"^\d{4}-\d\d-\d\d", s))
            dt = datetime.fromisoformat(s)
        check(
            dt.tzinfo is None
            and (kind != "Date" or not dt.time().isoformat().strip("0:."))
        )
        return dt.date() if kind == "Date" else dt
    return s


def infer(label: str, values: list, o: dict) -> dict:
    """Explain sampled evidence and avoid numerical treatment of keys."""
    non = [x for x in values if not missing(x, o)]
    sensitive = bool(
        re.search(
            r"email|e.mail|phone|address|password|secret|customer|ssn|account|name|token",
            label,
            re.IGNORECASE,
        )
        or any("@" in str(x) for x in non)
    )
    key = bool(
        re.search(
            r"(?:^|[\W_])id$|code|postal|zip|phone|account|identifier|number",
            label,
            re.IGNORECASE,
        )
        or any(re.fullmatch(r"0\d+", str(x)) for x in non)
    )
    kinds = set()
    for x in non:
        for k in ("Boolean", "Integer", "Decimal", "Date", "Datetime"):
            if k == "Date" and (isinstance(x, datetime) or len(str(x)) > 10):
                continue
            try:
                parse(x, k, o)
            except (ValueError, ArithmeticError):
                continue
            kinds.add(k)
            break
        else:
            kinds.add("Text")
    if key:
        kind = "Identifier"
    elif not non:
        kind = "Unknown"
    elif kinds <= {"Integer", "Decimal"}:
        kind = (
            "Float"
            if any("e" in str(x).lower() for x in non)
            else ("Decimal" if "Decimal" in kinds else "Integer")
        )
    elif kinds <= {"Date", "Datetime"}:
        kind = "Datetime" if "Datetime" in kinds else "Date"
    elif len(kinds) > 1:
        kind = "Mixed"
    else:
        kind = next(iter(kinds))
    if kind == "Text" and len(set(non)) <= max(2, len(non) // 2):
        kind = "Category"
    role = (
        "Sensitive"
        if sensitive
        else "Measure"
        if kind in TYPES[:3]
        else "Time"
        if kind in TYPES[4:6]
        else "Category"
        if kind in ("Boolean", "Category")
        else "Identifier"
        if key
        else "Text"
    )
    return {
        "kind": kind,
        "inferred": kind,
        "role": role,
        "policy": "Preserve",
        "constant": "",
        "currency": "",
        "key": False,
        "unique": False,
        "low": "",
        "high": "",
        "additive": False,
        "evidence": f"{len(non)} present / {len(values)} sampled",
        "sample": [
            "••••" if sensitive else "∅" if missing(x, o) else str(x)[:55]
            for x in values[:5]
        ],
    }
