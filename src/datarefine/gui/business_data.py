"""Read bounded retail aggregates and reconcile their identities and populations."""

import csv
import hashlib
import io
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from datarefine.analysis.metrics import bridge_totals
from datarefine.analysis.query_runner import OUTPUTS, QUERIES, SCHEMAS
from datarefine.currency import CURRENCY
from datarefine.gui.profile_data import unique
from datarefine.gui.reports import _read
from datarefine.gui.snapshot import Stale, count, money, require, snapshot

G = "gross_candidate_sales"
C = "cancellation_value"
N = "net_candidate_sales"
S = "total_signed_transaction_amount"
I = "qualifying_purchase_invoices"
A = "average_order_value"
R = "cancellation_to_sales_unit_pct"
H = "gross_contribution_pct"
BANDS = ("top_1_pct", "next_9_pct", "remaining_90_pct")
SEGMENTS = {
    "Champions",
    "Loyal customers",
    "Potential loyalists",
    "At-risk customers",
    "Inactive customers",
    "Other customers",
    "New or recent customers",
}
LIMITS = (120, 300, 8000, 3, 120, 8000, 7, 8000)
SUMMARY = "analysis/analysis_summary.json"
RUN = "pipeline/pipeline_run_summary.json"
MANIFEST = "charts/visualization_manifest.json"
DB = "quality/database_reconciliation.json"
AUDIT = "quality/cleaning_summary.json"


def number(text: str) -> Decimal:
    """Bound SQL ratio precision before parsing."""
    if re.fullmatch("0E-[0-9]{1,2}", text):
        return Decimal(0)
    require(bool(re.fullmatch(r"-?[0-9]{1,15}(?:\.[0-9]{1,32})?", text)))
    return Decimal(text)


def near(text: str, expected: Decimal) -> None:
    """Allow only PostgreSQL division rounding, never differences in totals."""
    require(abs(number(text) - expected) <= Decimal("0.00000001"))


def read(root: Path) -> tuple:
    """Bind all eight approved reports to the same successful pipeline."""
    original = _read(root, RUN)
    run = json.loads(original, object_pairs_hook=unique)
    overview = snapshot(root)
    hashes = {}
    for stage in run["stages"]:
        for key, digest in stage["output_artifacts"].items():
            require(hashes.setdefault(key, digest) == digest)

    def checked(name: str) -> bytes:
        raw = _read(root, name)
        if hashlib.sha256(raw).hexdigest() != hashes["reports/" + name]:
            raise Stale
        return raw

    summary, manifest, db, audit = [
        json.loads(checked(name), object_pairs_hook=unique)
        for name in (SUMMARY, MANIFEST, DB, AUDIT)
    ]
    ids = run["component_run_ids"]
    require(
        manifest["currency"] == CURRENCY
        and manifest["audit_run_id"] == ids["audit"] == audit["audit_run_id"]
        and ids["analysis"]
        == manifest["analysis_run_id"]
        == hashes["reports/" + SUMMARY]
        and ids["database_load"] == db["run_id"]
        and ids["visualization"] == manifest["visualization_run_id"]
        and audit["duplicate_policy"] == "flag"
        and db["full_field_fidelity_mismatches"] == 0
    )
    require(
        run["source_sha256"]
        == audit["source_sha256"]
        == db["source_sha256"]
        != run["processed_sha256"]
    )
    for val, size in [
        (run["pipeline_run_id"], 32),
        (run["source_sha256"], 64),
        (ids["audit"], 32),
        (ids["visualization"], 32),
        (db["run_id"], 32),
        (run["processed_sha256"], 64),
    ]:
        require(bool(re.fullmatch(f"[0-9a-f]{{{size}}}", val)))
    csv_hashes = summary["analytical_csv_sha256"]
    require(
        csv_hashes == manifest["analytical_input_sha256"]
        and set(csv_hashes) == set(OUTPUTS.values())
    )
    tables = []
    for i, key in enumerate(QUERIES):
        name = OUTPUTS[key]
        raw = checked("analysis/" + name)
        if hashlib.sha256(raw).hexdigest() != csv_hashes[name]:
            raise Stale
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        fields = SCHEMAS[key]
        require(tuple(next(reader, [])) == fields)
        rows = []
        for values in reader:
            require(len(rows) < LIMITS[i] and all(len(v) <= 120 for v in values))
            rows.append(dict(zip(fields, values, strict=True)))
        require(bool(rows))
        tables.append(rows)
    if original != _read(root, RUN):
        raise Stale
    return run, summary, db, audit, tables, overview


def integer(value: str) -> int:
    """SQL counts are unsigned integers."""
    require(bool(re.fullmatch("[0-9]{1,11}", value)))
    return int(value)


def label(row: dict) -> str:
    """Keep fixed-format stock codes and plain catalog text only."""
    code = row["stock_code"]
    desc = row.get("reference_description", "")
    require(bool(re.fullmatch("[a-zA-Z0-9 _]{1,24}", code)) and code.strip() == code)
    require(bool(re.fullmatch(r"""[A-Za-z0-9 !"&'()*+,./£-]{0,60}""", desc)))
    return code


def growth(previous: dict | None, row: dict, column: str) -> str:
    """Match the SQL denominator and partial-period rules."""
    prefix = "gross" if column == G else "net"
    status = row[prefix + "_growth_status"]
    rate = row[prefix + "_growth_pct"]
    before = row["previous_" + column]
    delta = row[prefix + "_absolute_change"]
    if previous is None:
        require(not before and not delta)
        expected = "no_previous_month"
    else:
        require(
            before == previous[column]
            and money(delta) == money(row[column]) - money(before)
        )
        if "True" in (previous["is_partial_month"], row["is_partial_month"]):
            expected = "partial_period"
        elif money(before) <= 0:
            expected = "zero_gross_base" if column == G else "nonpositive_net_base"
        else:
            expected = "comparable"
            near(rate, 100 * money(delta) / money(before))
    require(status == expected and (expected == "comparable" or not rate))
    return rate


def validate(data: tuple) -> None:
    """Cross-check the bridge, monthly comparisons, products and customers."""
    _run, s, db, audit, tables, overview = data
    months, countries, products, bands, changes, _cancels, _segments, _curve = tables
    b = s["financial_bridge"]
    classes = s["financial_bridge_by_classification"]
    require(
        len(classes) == len(db["database_classification_counts"])
        and {r["transaction_type"]: count(r["line_count"]) for r in classes}
        == db["database_classification_counts"]
    )
    for r in classes:
        require(count(r["flagged_duplicate_lines"]) <= r["line_count"])
        signed = money(r["signed_amount"])
        dedup = money(r["deduplicated_signed_amount"])
        require(
            signed
            == money(r["positive_amount"]) + money(r["negative_amount"])
            == dedup + money(r["duplicate_signed_amount"])
            and dedup
            == money(r["deduplicated_positive_amount"])
            + money(r["deduplicated_negative_amount"])
        )
    require(
        b == bridge_totals(classes)
        and b["flagged_duplicate_lines"]
        == db["database_quality_flags"]["is_exact_duplicate"]
    )
    gross = money(b[G])
    orders = count(s["overall_purchase_invoices"])
    require(0 < orders <= count(db["database_table_counts"]["invoices"]))
    near(s["overall_average_order_value"], gross / orders)
    require(sum(db["database_classification_counts"].values()) == s["database_rows"])
    require(
        money(b[C]) >= 0
        and all(
            money(b[k]) >= 0
            for k in (
                "without_flagged_duplicates_gross",
                "without_flagged_duplicates_cancellation",
            )
        )
    )
    for row in months:
        require(integer(row["distinct_purchasing_customers"]) <= integer(row[I]))
        integer(row["cancelled_units"])
    require(
        sum(integer(row["units_sold"]) for row in months)
        == sum(integer(row["units_sold"]) for row in products)
    )
    require(
        max(integer(row[I]) for row in months)
        <= orders
        <= sum(integer(row[I]) for row in months)
    )
    for rows in (months, products, countries, bands):
        for r in rows:
            require(
                money(r[G]) >= 0
                and money(r[C]) >= 0
                and money(r[G]) - money(r[C]) == money(r[N])
            )
            if I in r:
                n = integer(r[I])
                require(n <= orders)
                if n:
                    near(r[A], money(r[G]) / n)
                else:
                    require(not r[A] and money(r[G]) == 0)
        if rows is not bands:
            for field in (G, C, N):
                require(sum(money(r[field]) for r in rows) == money(b[field]))
    require(sum(money(r[S]) for r in months) == money(b[S]))
    previous = None
    for month, row in zip(months, changes, strict=True):
        require(
            all(month[k] == row[k] for k in ("month_start", "is_partial_month", G, N))
        )
        require(month["is_partial_month"] in {"True", "False"})
        for col in (G, N):
            growth(previous, row, col)
        previous = row
    require(
        len(countries) == len(db["database_financial"]["by_country"])
        and {r["country"] for r in countries}
        == set(db["database_financial"]["by_country"])
    )
    last = None
    for position, r in enumerate(sorted(countries, key=lambda x: -money(x[G])), 1):
        if position == 1 or r[G] != last:
            rank = position
        require(integer(r["country_rank"]) == rank)
        last = r[G]
        near(r[H], 100 * money(r[G]) / gross)
        require(integer(r["distinct_purchasing_customers"]) <= integer(r[I]))
    validate_products(s, tables, gross, overview)
    validate_customers(s, db, audit, tables)


def validate_products(s: dict, tables: list, gross: Decimal, overview: dict) -> None:
    """Use the observed cumulative curve, with no assumed Pareto ratio."""
    products, cancels, curve = tables[2], tables[5], tables[7]
    lookup = {label(r): r for r in products}
    require(len(lookup) == len(products) == int(overview["values"][4]))
    limit = count(s["minimum_sales_units_for_cancellation_ratio"])
    require(limit == 100)
    ranks = {
        v: i
        for i, v in enumerate(sorted({money(r[G]) for r in products}, reverse=True), 1)
    }
    for r in products:
        require(integer(r["product_sales_rank"]) == ranks[money(r[G])])
        require(integer(r["qualifying_invoice_count"]) <= integer(r["units_sold"]))
    eligible = {k for k, r in lookup.items() if integer(r["units_sold"]) >= limit}
    require(len(eligible) == len(cancels) and {label(r) for r in cancels} == eligible)
    for r in cancels:
        p = lookup[r["stock_code"]]
        require(
            r[I] == p["qualifying_invoice_count"]
            and integer(r["cancellation_candidate_invoices"])
            <= integer(r["cancellation_candidate_units"])
        )
        integer(r["ambiguous_c_prefix_lines"])
        require(
            r["reference_description"] == p["reference_description"]
            and r[C] == p[C]
            and r["qualifying_units_sold"] == p["units_sold"]
        )
        near(
            r[R],
            Decimal(100)
            * integer(r["cancellation_candidate_units"])
            / integer(p["units_sold"]),
        )
    codes = {k for k, r in lookup.items() if money(r[G]) > 0}
    require(
        len(codes) == len(curve) == overview["products"]
        and codes == {label(r) for r in curve}
    )
    running = Decimal(0)
    last = gross
    for rank, r in enumerate(curve, 1):
        amount = money(r[G])
        require(
            amount <= last
            and integer(r["product_sales_rank"]) == rank
            and r[G] == lookup[r["stock_code"]][G]
        )
        last = amount
        running += amount
        require(running == money(r["cumulative_sales_amount"]))
        near(r["individual_sales_contribution_pct"], 100 * amount / gross)
        near(r["cumulative_sales_contribution_pct"], 100 * running / gross)
        for pct, cut in zip((50, 80, 90), overview["cutoffs"], strict=True):
            require(
                integer(r[f"products_to_{pct}_pct"]) == cut
                and (rank >= cut) == (running * 100 >= pct * gross)
            )
    require(running == gross)


def validate_customers(s: dict, db: dict, audit: dict, tables: list) -> None:
    """Reconcile only public cohorts, including their separate denominator."""
    months, bands, groups = tables[0], tables[3], tables[6]
    buyers = count(s["eligible_identifiable_customers"])
    identifiable = count(db["database_table_counts"]["customers"])
    require(
        buyers <= identifiable == audit["privacy"]["distinct_pseudonymous_customers"]
    )
    require(
        count(audit["missing_values"]["missing_customer_after"])
        == db["database_quality_flags"]["missing_customer"]
        <= s["database_rows"]
    )
    gross = money(s["identifiable_customer_gross"])
    require(0 < gross <= money(s["financial_bridge"][G]))
    for rows, source in [
        (groups, "rfm_segments"),
        (bands, "customer_contribution_bands"),
    ]:
        require(
            sum(integer(r["customer_count"]) for r in rows) == buyers
            and sum(money(r[G]) for r in rows) == gross
        )
        for r, stored in zip(rows, s[source], strict=True):
            require({k: str(v) for k, v in stored.items()} == r)
    require(len({r["segment"] for r in groups}) == len(groups))
    for r in groups:
        require(
            r["segment"] in SEGMENTS
            and integer(r["min_recency_days"]) <= integer(r["max_recency_days"])
        )
        require(
            integer(r["total_purchase_invoices"]) >= integer(r["customer_count"]) > 0
        )
        near(r["average_customer_monetary"], money(r[G]) / integer(r["customer_count"]))
    require(
        sum(integer(r["total_purchase_invoices"]) for r in groups)
        == sum(integer(r[I]) for r in bands)
    )
    reference = date.fromisoformat(groups[0]["reference_date"])
    require(
        all(r["reference_date"] == reference.isoformat() for r in groups)
        and (reference - timedelta(days=1)).strftime("%Y-%m")
        == months[-1]["month_start"][:7]
    )
    start = 1
    for r, key, end in zip(
        bands, BANDS, ((buyers + 99) // 100, (buyers + 9) // 10, buyers), strict=True
    ):
        require(
            r["contribution_band"] == key
            and integer(r["first_rank"]) == start
            and integer(r["last_rank"]) == end
            and integer(r["customer_count"]) == end - start + 1
        )
        require(
            date.fromisoformat(r["earliest_first_purchase_date"])
            <= date.fromisoformat(r["latest_recent_purchase_date"])
            < reference
        )
        near(r["customer_gross_contribution_pct"], 100 * money(r[G]) / gross)
        start = end + 1
