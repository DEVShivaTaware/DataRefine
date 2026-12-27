"""Allowed chart configurations over a single verified table."""

import math
from collections import Counter
from decimal import Decimal, localcontext

from . import check
from .engine import public, statistics

KINDS = [
    "Missing",
    "Duplicates",
    "Cleaning",
    "Histogram",
    "Box plot",
    "Frequency",
    "Timeline",
    "Scatter",
    "Correlation",
]


def chart(report: dict, table: list, spec: dict) -> dict:
    """Keep exact values until the rendering boundary."""
    with localcontext() as ctx:
        ctx.prec = 90
        return build(report, table, spec)


def build(report: dict, table: list, spec: dict) -> dict:
    cols = [c for c in report["columns"] if public(c)]
    mode = spec.get("mode", "Missing")
    x, y = int(spec.get("x", 0)), int(spec.get("y", 0))
    check(mode in KINDS and 0 <= x < len(cols) and 0 <= y < len(cols))
    a, b = cols[x], cols[y]
    kind = "bar"
    note = "Source records"
    labels = []
    values = []
    if mode == "Missing":
        labels = [c["label"] for c in cols]
        values = [c["missing"] for c in cols]
    elif mode == "Cleaning":
        labels = ["Before", "After"]
        values = [sum(c["missing"] for c in cols), report["afterMissing"]]
        note = "Missing cells · retained columns"
    elif mode == "Duplicates":
        labels = ["First occurrences", "Repeated rows"]
        values = [report["rows"] - report["duplicates"], report["duplicates"]]
    else:
        numeric = ("Currency", "Measure")
        data = [r for r in table if r[x + 1] is not None]
        if spec.get("filter", ""):
            check(len(spec["filter"]) <= 80)
            data = [r for r in data if str(r[x + 1]) == spec["filter"]]
        check(data, "No matching observations")
        note = (
            f"{a['label']} {a['currency']} · {len(data)} of {len(table)} processed rows"
        )
        if mode in ("Frequency", "Timeline"):
            temporal = mode == "Timeline"
            check(
                a["role"] == ("Time" if temporal else "Category"),
                "Select a matching time or category column",
            )
            group = spec.get("group", "Month")
            agg = spec.get("agg", "Count")
            check(agg in ("Count", "Mean", "Sum") and group in ("Month", "Day", "Year"))
            if agg != "Count":
                check(
                    b["role"] in numeric and (agg != "Sum" or "after" in b),
                    "Select an approved measure for aggregation",
                )
            counts = Counter()
            sums = Counter()
            for r in data:
                key = str(r[x + 1])
                if temporal:
                    key = key[: {"Month": 7, "Day": 10, "Year": 4}[group]]
                if agg != "Count" and r[y + 1] is None:
                    continue
                counts[key] += 1
                if agg != "Count":
                    sums[key] += Decimal(r[y + 1])
            labels = (
                sorted(counts)[:60]
                if temporal
                else [k for k, _ in counts.most_common(15)]
            )
            check(labels, "No groups")
            values = [
                counts[k]
                if agg == "Count"
                else float(sums[k] / (counts[k] if agg == "Mean" else 1))
                for k in labels
            ]
            note += (
                f" · {agg} "
                + (b["label"] + " " + b["currency"] if agg != "Count" else "")
                + f" · {len(labels)}/{len(counts)} groups"
            )
            if temporal:
                kind = "line"
        elif mode in ("Histogram", "Box plot"):
            check(a["role"] in numeric, "Select a measure")
            arr = [Decimal(r[x + 1]) for r in data]
            if mode == "Histogram":
                low, high = min(arr), max(arr)
                n = min(15, math.ceil(math.sqrt(len(arr)))) if low != high else 1
                width = (high - low) / n or Decimal(1)
                values = [0] * n
                for v in arr:
                    values[min(n - 1, int((v - low) / width))] += 1
                labels = [
                    f"{low + i * width:.5g} – {low + (i + 1) * width:.5g}"
                    for i in range(n)
                ]
                note += " · left closed, final bin inclusive"
            else:
                stat = statistics(arr)
                check("whiskers" in stat, "Box plot needs four observations")
                labels = [a["label"]]
                values = [list(map(float, stat["whiskers"]))]
                kind = "boxplot"
                note += f" · {stat['outliers']} outliers outside whiskers"
        else:
            check(
                x != y and a["role"] in numeric and b["role"] in numeric,
                "Choose two different numerical measures",
            )
            pairs = [
                (Decimal(r[x + 1]), Decimal(r[y + 1]))
                for r in data
                if r[y + 1] is not None
            ]
            n = len(pairs)
            check(n >= 3, "At least three complete pairs required")
            note = f"{a['label']} × {b['label']} · {n} complete pairs of {len(table)}"
            if mode == "Scatter":
                kind = "scatter"
                values = [[float(u), float(v)] for u, v in pairs[:: math.ceil(n / 500)]]
                note += f" · systematic sample of {len(values)}"
            else:
                u = sum(z[0] for z in pairs) / n
                v = sum(z[1] for z in pairs) / n
                denom = (
                    sum((i - u) ** 2 for i, j in pairs)
                    * sum((j - v) ** 2 for i, j in pairs)
                ).sqrt()
                check(denom, "Constant series has no correlation")
                r = float(sum((i - u) * (j - v) for i, j in pairs) / denom)
                kind = "heatmap"
                labels = [a["label"], b["label"]]
                values = [[0, 0, 1], [1, 0, r], [0, 1, r], [1, 1, 1]]
                note += f" · Pearson r = {r:.5f} · association only"
    return {
        "generic": True,
        "kind": kind,
        "labels": [s[:45] for s in labels],
        "values": values,
        "note": note,
    }
