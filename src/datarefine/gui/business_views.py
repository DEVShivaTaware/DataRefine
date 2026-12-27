"""Compact retail views. Only the visible page and chart enter Qt."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from datarefine.currency import CURRENCY, CURRENCY_NOTE, sterling
from datarefine.gui.business_data import A, C, G, H, I, N, R, S, number, read, validate
from datarefine.gui.page_export import safe_text
from datarefine.gui.snapshot import money, require

PAGE = 25
P = "stock_code"
Q = "customer_count"
D = "reference_description"
U = "cancellation_candidate_units"
T = "units_sold"
M = "month_start"
Y = "gross_growth_pct"
J = "customer_gross_contribution_pct"
METRICS = (G, N, C)
HEAD = {
    G: "Gross",
    C: "Cancellation",
    N: "Net",
    I: "Invoices",
    M: "Month",
    Y: "Gross MoM",
    P: "Code",
    T: "Sold units",
    U: "Cancelled",
    R: "Unit ratio",
    Q: "Customers",
    "segment": "Segment",
    "total_purchase_invoices": "Invoices",
    "average_customer_monetary": "Mean spend",
    "country": "Country",
    H: "Gross share",
    J: "Gross share",
    "cohort": "Cohort",
    A: "Order value",
}
AMOUNTS = {G, C, N, A, "average_customer_monetary"}
NAMES = {M, P, "segment", "country", "cohort"}
SHARES = {H, J, R, Y}
BAND_LABELS = ["Top 1%", "Next 9%", "Remaining 90%"]


def display(key: str, v: str) -> str:
    """Format exact values independently of CSV cells."""
    if not v:
        return "—"
    if key in NAMES:
        return v
    if key in AMOUNTS:
        return sterling(v)
    if key in SHARES:
        x = number(v)
        return "<0.01%" if 0 < x < Decimal(".01") else f"{x:.2f}%"
    return f"{int(v):,}"


def card(name: str, value: object, kind: str = "", hint: str = "") -> list:
    """Represent a label or animated amount with its denominator."""
    return [name, str(value), kind, hint or name]


@dataclass(frozen=True)
class Table:
    """Approved field order and immutable row membership."""

    fields: tuple
    rows: tuple

    def select(self, search: str, sort: int, desc: bool, page: int) -> tuple[list, int]:
        """Sort on exact values, keeping undefined growth last."""
        require(0 <= sort < len(self.fields) and 0 <= page <= 320 and len(search) <= 96)
        key = self.fields[sort]
        first = self.fields[0]
        needle = search.strip().casefold()
        rows = [
            r
            for r in self.rows
            if not needle
            or needle in r[first].casefold()
            or needle in r.get(D, "").casefold()
        ]
        ordered = sorted(
            (r for r in rows if r[key]),
            key=lambda r: r[key] if key in NAMES else Decimal(r[key]),
            reverse=desc,
        )
        ordered.extend(r for r in rows if not r[key])
        return ordered[page * PAGE : (page + 1) * PAGE], len(rows)

    def export(self, rows: list) -> tuple:
        """Use one local page only. Retain unrounded ratios and averages."""
        require(0 < len(rows) <= PAGE)
        fields = self.fields
        if fields[0] == M:
            fields += ("is_partial_month", "gross_growth_status")
        headers = [k + ("_" + CURRENCY if k in AMOUNTS else "") for k in fields]

        def cell(k: str, v: str) -> str:
            if k in NAMES or k in {"is_partial_month", "gross_growth_status"}:
                return safe_text(v)
            return format(Decimal(v), "f") if v else ""

        return headers, [[cell(k, r[k]) for k in fields] for r in rows]


@dataclass(frozen=True)
class Business:
    """A single verified generation owned by the desktop controller."""

    info: dict
    tables: tuple
    charts: tuple

    def view(
        self,
        index: int,
        tab: int,
        metric: int,
        top: int,
        search: str,
        sort: int,
        desc: bool,
        page: int,
    ) -> tuple:
        """Rank full populations independently of table-local controls."""
        require(
            0 <= index < 4
            and 0 <= tab < len(self.charts[index])
            and 0 <= metric < 3
            and top in (5, 10, 20)
        )
        chart = self.charts[index][tab].copy()
        table = self.tables[index][tab]
        if chart["kind"] == "rank":
            key = R if tab == 2 else METRICS[metric]
            leaders = sorted(table.rows, key=lambda r: -Decimal(r[key]))[:top]
            chart.update(
                label=HEAD[key],
                percent=key == R,
                rows=[
                    [r[table.fields[0]], r[key], display(key, r[key])] for r in leaders
                ],
            )
        rows, total = table.select(search, sort, desc, page)
        cells = []
        for r in rows:
            values = [display(k, r[k]) for k in table.fields]
            if index == 0:
                values[0] = values[0][:7] + (
                    " *" if r["is_partial_month"] == "True" else ""
                )
            cells.append(values)
        return (
            {
                "chart": chart,
                "headers": [HEAD[k] for k in table.fields],
                "cells": cells,
                "details": [detail(index, r) for r in rows],
                "total": total,
                "pageSize": PAGE,
            },
            table,
            rows,
        )


def detail(index: int, r: dict) -> str:
    """Only approved text and aggregates are eligible for plain-text detail."""
    if index == 0:
        return f"{r[M][:7]}   ·   Signed {sterling(r[S])}   ·   Net growth {display(Y, r['net_growth_pct'])}   ·   {r['gross_growth_status'].replace('_', ' ')}"
    if index == 1:
        desc = r[D] or "No unique reference description"
        ratio = display(R, r[R]) if r[R] else "Not eligible"
        return (
            f"{r[P]}   ·   {desc}\nGross {sterling(r[G])}    Cancellation {sterling(r[C])}    Net {sterling(r[N])}\n"
            f"Sold {int(r[T]):,}    Cancelled units {display(U, r[U])}    Ratio {ratio}"
        )
    if index == 2:
        if "segment" in r:
            return (
                f"{r['segment']}   ·   {int(r[Q]):,} customers   ·   Recency {r['min_recency_days']}–{r['max_recency_days']} days\n"
                f"{int(r['total_purchase_invoices']):,} invoices    Gross {sterling(r[G])}    Mean per customer {sterling(r['average_customer_monetary'])}"
            )
        return f"{r['cohort']}   ·   Ranks {r['first_rank']}–{r['last_rank']}    {r[Q]} buyers    Gross {sterling(r[G])}    Net {sterling(r[N])}    AOV {sterling(r[A])}"
    return f"{r['country']}   ·   {int(r[I]):,} invoices    {int(r['distinct_purchasing_customers']):,} buyers    AOV {display(A, r[A])}\nGross {sterling(r[G])}    Cancellation {sterling(r[C])}    Net {sterling(r[N])}"


def project(data: tuple) -> Business:
    """Construct all pages together, without independent per-page refreshes."""
    run, s, db, audit, tables, overview = data
    months, markets, products, bands, changes, cancels, groups, curve = tables
    b = s["financial_bridge"]
    gross, cancel, net, other, signed = [
        money(b[k]) for k in (G, C, N, "other_signed_amount", S)
    ]
    orders = s["overall_purchase_invoices"]
    buyers = s["eligible_identifiable_customers"]
    counts = db["database_table_counts"]
    missing = audit["missing_values"]["missing_customer_after"]
    minimum = s["minimum_sales_units_for_cancellation_ratio"]
    ranks = overview["cutoffs"]
    leaders = sorted(markets, key=lambda r: -money(r[G]))
    top = leaders[0]
    biggest = max(groups, key=lambda r: int(r[Q]))
    ratio = 100 * cancel / gross
    cards = [
        [
            card("Gross candidate", gross, "money", "Positive sale candidate amounts"),
            card(
                "Cancellations",
                cancel,
                "money",
                "Magnitude of negative cancellation candidates",
            ),
            card("Net candidate", net, "money", "Gross less cancellation amount"),
            card(
                "Order value",
                f"{gross / orders:.3f}",
                "money",
                "Gross divided by distinct purchase invoices",
            ),
            card(
                "Purchase invoices",
                orders,
                "",
                "Distinct qualifying invoices across the full period",
            ),
            card(
                "Cancellation ratio",
                f"{ratio:.2f}",
                "pct",
                "Cancellation amount divided by gross",
            ),
        ],
        [
            card("Product codes", counts["products"]),
            card(
                "Qualifying products",
                len(curve),
                "",
                "Products with positive candidate gross",
            ),
            card("Gross leader", curve[0][P], "text", sterling(curve[0][G])),
            *[
                card(f"Codes for {p}% gross", r)
                for p, r in zip((50, 80, 90), ranks, strict=True)
            ],
        ],
        [
            card("Identifiable customers", counts["customers"]),
            card("Purchasing customers", buyers),
            card("Missing ID lines", missing),
            card(
                "Top 1% gross share",
                bands[0][J],
                "pct",
                "Share of identifiable gross only",
            ),
            card("RFM segments", len(groups)),
            card("Largest segment", biggest[Q], "", biggest["segment"]),
        ],
        [
            card("Markets", len(markets)),
            card("Leading market", top["country"], "text"),
            card("Leader gross", top[G], "money"),
            card("Leader share", top[H], "pct"),
            card(
                "Top 5 gross share",
                100 * sum(money(r[G]) for r in leaders[:5]) / gross,
                "pct",
            ),
            card("All markets", gross, "money"),
        ],
    ]
    compare = []
    for name, key in zip(
        ("Gross", "Cancellation", "Net"), ("gross", "cancellation", "net"), strict=True
    ):
        actual = money(b[{"gross": G, "cancellation": C, "net": N}[key]])
        simulated = money(b["without_flagged_duplicates_" + key])
        compare.append(
            [name, sterling(actual), sterling(simulated), sterling(simulated - actual)]
        )
    sales = tuple({**r, **c} for r, c in zip(months, changes, strict=True))
    monthly = Table((M, G, C, N, I, Y), sales)
    eligible = {r[P]: r for r in cancels}
    combined = tuple(
        {
            **r,
            U: eligible.get(r[P], {}).get(U, ""),
            R: eligible.get(r[P], {}).get(R, ""),
        }
        for r in products
    )
    catalog = Table((P, G, C, N, T), combined)
    ratios = Table((P, R, T, U, C), tuple(r for r in combined if r[R]))
    segments = Table(
        ("segment", Q, "total_purchase_invoices", G, "average_customer_monetary"),
        tuple(groups),
    )
    cohorts = Table(
        ("cohort", Q, G, N, J),
        tuple(
            {**r, "cohort": name} for r, name in zip(bands, BAND_LABELS, strict=True)
        ),
    )
    countries = Table(("country", G, C, N, H), tuple(leaders))
    x = [r[M][:7] + (" *" if r["is_partial_month"] == "True" else "") for r in months]
    # Exact cumulative points, with every threshold explicitly retained.
    points = sorted(
        {1, len(curve), *ranks, *range(1, len(curve) + 1, max(1, len(curve) // 110))}
    )
    pareto = [
        [
            i,
            curve[i - 1]["cumulative_sales_contribution_pct"],
            sterling(curve[i - 1][G]),
        ]
        for i in points
    ]

    def donut(title: str, rows: list, note: str) -> dict:
        return {"kind": "share", "title": title, "rows": rows, "note": note}

    charts = (
        (
            {
                "kind": "combo",
                "title": "Monthly sales",
                "labels": x,
                "rows": [[r[G], r[C], r[N]] for r in months],
                "note": "* Partial boundary month. Use the legend to toggle series and drag the slider to zoom.",
            },
            {
                "kind": "growth",
                "title": "Monthly growth",
                "labels": x,
                "rows": [r[Y] or None for r in changes],
                "note": "Gross change vs prior complete month. Gaps indicate partial periods or an unavailable base.",
            },
            {
                "kind": "bridge",
                "title": "Financial bridge",
                "rows": list(map(str, [gross, -cancel, net, other, signed])),
                "note": "Gross less cancellations gives net. Add the other signed classifications to reach the full signed amount.",
            },
        ),
        (
            {
                "kind": "rank",
                "title": "Product ranking",
                "note": "Ranked by stock code totals. Select a table row for the verified reference description, where available.",
            },
            {
                "kind": "pareto",
                "title": "Concentration",
                "rows": pareto,
                "cuts": ranks,
                "note": "Cumulative gross by product rank. Points sample the exact curve and include every threshold crossing.",
            },
            {
                "kind": "rank",
                "title": "Cancellation ratios",
                "note": f"At least {minimum} sold units. Unmatched cancellations can exceed 100% of sold units. This is not a return probability.",
            },
        ),
        (
            donut(
                "RFM segments",
                [[r["segment"], r[Q]] for r in groups],
                f"Recency, frequency and monetary scores at {groups[0]['reference_date']}. Only {buyers:,} identifiable purchasing customers qualify.",
            ),
            donut(
                "Customer contribution",
                [[r["cohort"], r[G]] for r in cohorts.rows],
                f"Of {sterling(s['identifiable_customer_gross'])} identifiable gross, {bands[0][Q]} buyers contribute {display(J, bands[0][J])}. Remaining {buyers - int(bands[0][Q]):,} contribute {100 - number(bands[0][J]):.2f}%.",
            ),
        ),
        (
            {
                "kind": "rank",
                "title": "Market ranking",
                "note": "Original country labels. All qualifying lines contribute, including those without a customer ID.",
            },
            donut(
                "Market concentration",
                [[r["country"], r[G]] for r in leaders[:5]]
                + [["Other markets", str(sum(money(r[G]) for r in leaders[5:]))]],
                f"Top five plus remaining markets. Shares use all {sterling(gross)} gross candidate sales.",
            ),
        ),
    )
    info = {
        "cards": cards,
        "columnCapacity": max(len(t.fields) for t in (monthly, catalog, ratios, segments, cohorts, countries)),
        "stamp": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "dataset": run["processed_sha256"][:10],
        "load": db["run_id"][:10],
        "identity": run["component_run_ids"]["analysis"][:12],
        "currency": CURRENCY,
        "caveat": CURRENCY_NOTE.split("conversion. ")[-1],
        "compare": compare,
        "duplicates": b["flagged_duplicate_lines"],
        "tabs": [[item["title"] for item in group] for group in charts],
    }
    return Business(
        info,
        (
            (monthly, monthly, monthly),
            (catalog, catalog, ratios),
            (segments, cohorts),
            (countries, countries),
        ),
        charts,
    )


def load_business(root: Path) -> Business:
    """Validate before publishing a generation."""
    data = read(root)
    validate(data)
    return project(data)
