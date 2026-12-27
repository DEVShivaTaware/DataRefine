"""Deterministic raw diagnostics and explicit transformation plan."""

import json
import re
import sys
import time
from collections import Counter
from collections.abc import Callable
from decimal import Decimal, localcontext

from . import check
from .source import POLICIES, ROLES, TYPES, missing, parse


def validate(columns: list, n: int) -> None:
    """Only meaningful roles can request statistical operations."""
    check(len(columns) == n)
    for c in columns:
        k, r, p = c["kind"], c["role"], c["policy"]
        check(k in TYPES and r in ROLES and p in POLICIES)
        check(
            r not in ("Currency", "Measure") or k in TYPES[:3],
            "Measures need numeric types",
        )
        check(r != "Time" or k in TYPES[4:6], "Time requires Date or Datetime")
        check(
            r != "Identifier" or k in ("Identifier", "Text"),
            "Use Identifier type to preserve zeros",
        )
        check(
            r not in ("Identifier", "Sensitive", "Excluded") or p == "Preserve",
            "Preserve protected and identifier columns",
        )
        check(
            not c["currency"]
            or (r == "Currency" and re.fullmatch("[A-Z]{3}", c["currency"])),
            "Use one three-letter currency code",
        )
        check(
            not c["additive"] or r == "Measure" or (r == "Currency" and c["currency"]),
            "Confirm a single currency before summing",
        )
        check(
            p not in ("Trim", "Casefold") or k in ["Text", "Category", "Mixed"],
            "Normalization requires text",
        )
        if p == "Fill constant":
            check(
                k != "Identifier"
                and 0 < len(c["constant"]) <= 100
                and "\0" not in c["constant"]
            )
        check(not (c["low"] or c["high"]) or r in ("Measure", "Currency"))
    check(any(public(c) for c in columns), "Select at least one visible column")


def public(c: dict) -> bool:
    return c["role"] not in ("Sensitive", "Excluded")


def statistics(values: list) -> dict:
    """Linearly interpolated quantiles and sample deviation with Decimal."""
    a = sorted(values)
    n = len(a)
    if not n:
        return {}

    def q(i: int) -> Decimal:
        j, f = divmod((n - 1) * i, 4)
        return (a[j] * (4 - f) + a[min(j + 1, n - 1)] * f) / 4

    mean = sum(a) / n
    lower, upper = q(1), q(3)
    iqr = upper - lower
    lo, hi = lower - Decimal("1.5") * iqr, upper + Decimal("1.5") * iqr
    inner = [x for x in a if lo <= x <= hi]
    result = {
        "min": a[0],
        "max": a[-1],
        "mean": mean,
        "median": q(2),
        "q1": lower,
        "q3": upper,
        "iqr": iqr,
    }
    if n > 1:
        result["sampleSD"] = (sum((x - mean) ** 2 for x in a) / (n - 1)).sqrt()
    if n >= 4:
        result.update(
            lower=lo,
            upper=hi,
            outliers=n - len(inner),
            whiskers=[inner[0], lower, q(2), upper, inner[-1]],
        )
    return result


def duplicates(rows: list, keys: list) -> tuple:
    counts = Counter()
    repeated = set()
    for i, row in enumerate(rows, 1):
        k = tuple(row[j] for j in keys)
        if counts[k]:
            repeated.add(i)
        counts[k] += 1
    return repeated, sum(n > 1 for n in counts.values())


def strings(obj: object) -> object:
    return json.loads(json.dumps(obj, default=str, allow_nan=False))


def analyze(
    info: dict, rows: list, cols: list, drop: bool, tick: Callable = lambda: None
) -> tuple:
    """Return a private proposed table, source dispositions and safe public diagnostics."""
    with localcontext() as ctx:
        ctx.prec = 90
        return _analyze(info, rows, cols, drop, tick)


def _analyze(info: dict, rows: list, cols: list, drop: bool, tick: Callable) -> tuple:
    start = time.perf_counter()
    n = len(rows)
    validate(cols, len(info["labels"]))
    o = info["options"]
    dup, groups = duplicates(rows, list(range(len(cols))))
    keys = [i for i, c in enumerate(cols) if c["key"]]
    keydup, keygroups = duplicates(rows, keys) if keys else (set(), 0)
    missing_rows = [0] * n
    masks = [0] * n
    quarantine = set()
    columns = []
    converted = []
    changed_rows = {}
    profile_seconds = 0
    for j, c in enumerate(cols):
        tick()
        begin = time.perf_counter()
        kind, role, policy = c["kind"], c["role"], c["policy"]
        visible = public(c)
        raw = [row[j] for row in rows]
        reasons = Counter()
        values = []
        invalid = set()
        nulls = set()
        for i, x in enumerate(raw):
            if i % 4096 == 0:
                tick()
            reason = missing(x, o)
            if reason:
                reasons[reason] += 1
                nulls.add(i)
                missing_rows[i] += 1
                if j < 12:
                    masks[i] |= 1 << j
                values.append(None)
            elif not visible:
                values.append(None)
            else:
                try:
                    values.append(parse(x, kind, o))
                except (ValueError, ArithmeticError, OverflowError):
                    invalid.add(i)
                    values.append(None)
        present = [x for x in values if x is not None]
        counts = Counter(present)
        metrics = {}
        if visible:
            metrics.update(
                distinct=len(counts),
                invalid=len(invalid),
                uniquenessViolations=len(present) - len(counts)
                if c["unique"]
                else None,
            )
            if role in ("Measure", "Currency"):
                metrics.update(statistics(present))
                low = parse(c["low"], "Decimal", o) if c["low"] else None
                high = parse(c["high"], "Decimal", o) if c["high"] else None
                check(low is None or high is None or low <= high)
                metrics["rangeViolations"] = sum(
                    (low is not None and x < low) or (high is not None and x > high)
                    for x in present
                )
            if role == "Time" and present:
                metrics.update(first=min(present), last=max(present))
            if role == "Category":
                metrics["top"] = [[str(a)[:64], b] for a, b in counts.most_common(10)]
            if role in ("Text", "Category"):
                text = [str(x) for x in present]
                metrics.update(
                    outer=sum(x != x.strip() for x in text),
                    internal=sum(bool(re.search(r"\s{2,}", x)) for x in text),
                    caseVariants=len(set(text)) - len({x.casefold() for x in text}),
                    lengths=Counter(map(len, text)).most_common(10),
                )
        profile_seconds += time.perf_counter() - begin
        changes = []
        if visible:
            if policy == "Quarantine invalid":
                quarantine.update(i + 1 for i in invalid)
            if policy == "Quarantine missing":
                quarantine.update(i + 1 for i in nulls)
            if policy == "Fill constant":
                check(not missing(c["constant"], o))
                fill = parse(c["constant"], kind, o)
                for i in sorted(nulls):
                    values[i] = fill
                    changes.append(i)
            if policy in ("Trim", "Casefold"):
                for i, x in enumerate(values):
                    if x is not None:
                        y = x.strip() if policy == "Trim" else x.casefold()
                        if x != y:
                            changes.append(i)
                            values[i] = y
            converted.append(values)
        example = []
        if changes:
            changed_rows[f"c{j}"] = [k + 1 for k in changes]
            i = changes[0]
            example = [str(raw[i])[:50] if i not in nulls else "∅", str(values[i])[:50]]
        advice = []
        for count, action in [
            (metrics.get("outer"), "Trim outer spaces"),
            (metrics.get("caseVariants"), "Review case variants"),
            (len(nulls), "Review blanks before filling"),
            (len(invalid), "Correct type or quarantine"),
            (metrics.get("outliers"), "Inspect IQR flags without removal"),
        ]:
            if count and visible:
                advice.append(f"{action} · {count}")
        item = dict(
            label=info["labels"][j],
            field=f"c{j}",
            kind=kind,
            role=role,
            currency=c["currency"],
            policy=policy,
            missing=len(nulls),
            reasons=dict(reasons),
            complete=round(100 * (n - len(nulls)) / n, 4),
            changes=len(changes),
            example=example,
            advice=advice,
            **metrics,
        )
        if c["additive"]:
            item["before"] = sum(present, Decimal(0))
            item["filledAmount"] = sum((values[k] for k in changes), Decimal(0))
        columns.append(item)
    removed = dup - quarantine if drop else set()
    omit = removed | quarantine
    table = [
        [i, *r] for i, r in enumerate(zip(*converted, strict=True), 1) if i not in omit
    ]
    audit_start = time.perf_counter()
    visible = [c for c in columns if public(c)]
    for j, c in enumerate(visible, 1):
        c["afterMissing"] = sum(r[j] is None for r in table)
        if "before" in c:
            c["after"] = sum((r[j] for r in table if r[j] is not None), Decimal(0))
            c["delta"] = c["after"] - c["before"]
            c["excludedAmount"] = sum(
                (
                    converted[j - 1][k - 1]
                    for k in omit
                    if converted[j - 1][k - 1] is not None
                ),
                Decimal(0),
            )
            check(
                c["delta"] == c["filledAmount"] - c["excludedAmount"],
                "Additive reconciliation failed",
            )
    check(
        len(table) + len(removed) + len(quarantine) == n
        and {r[0] for r in table} | omit == set(range(1, n + 1))
    )

    def display(value: object) -> str:
        if isinstance(value, Decimal) and len(str(value)) > 26:
            return f"{value:.10g} (rounded)"
        return str(value)[:130]

    for c in columns:
        keys = (
            "distinct",
            "invalid",
            "reasons",
            "afterMissing",
            "min",
            "max",
            "mean",
            "median",
            "sampleSD",
            "q1",
            "q3",
            "iqr",
            "lower",
            "upper",
            "outliers",
            "first",
            "last",
            "outer",
            "internal",
            "caseVariants",
            "lengths",
            "rangeViolations",
            "uniquenessViolations",
            "before",
            "after",
            "delta",
            "top",
        )
        c["details"] = "   /   ".join(
            f"{key}  {display(c[key])}" for key in keys if c.get(key) is not None
        )
    repeats, _ = duplicates(table, list(range(1, len(visible) + 1)))
    size = min(12, len(cols))
    pairs = [
        [a, b, sum(bool(m & (1 << a)) and bool(m & (1 << b)) for m in masks)]
        for a in range(size)
        for b in range(size)
    ]
    end = time.perf_counter()
    report = {
        "rows": n,
        "width": len(cols),
        "types": dict(Counter(c["kind"] for c in columns)),
        "missing": sum(missing_rows),
        "complete": missing_rows.count(0),
        "incomplete": n - missing_rows.count(0),
        "distribution": dict(Counter(missing_rows)),
        "pairs": pairs,
        "duplicates": len(dup),
        "groups": groups,
        "keyDuplicates": len(keydup),
        "keyGroups": keygroups,
        "invalid": sum(c.get("invalid", 0) for c in columns),
        "columns": columns,
        "processed": len(table),
        "retainedColumns": len(visible),
        "removed": len(removed),
        "quarantined": len(quarantine),
        "afterDuplicates": len(repeats),
        "afterMissing": sum(c["afterMissing"] for c in visible),
        "sourceBytes": info["bytes"],
        "estimatedRowBytes": sys.getsizeof(rows)
        + sum(sys.getsizeof(row) + sum(map(sys.getsizeof, row)) for row in rows),
        "headerDuplicates": info["duplicateHeaders"],
        "timing": {
            "profile": profile_seconds,
            "clean": audit_start - start - profile_seconds,
            "audit": end - audit_start,
        },
    }
    return (
        strings(report),
        strings(table),
        {
            "missingPerRecord": missing_rows,
            "changedSourceRows": changed_rows,
            "removed": sorted(removed),
            "quarantined": sorted(quarantine),
            "duplicateRows": sorted(dup),
            "keyRepeats": sorted(keydup),
        },
    )
