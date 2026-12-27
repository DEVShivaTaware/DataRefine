"""Manifest checks and statistical invariants for raw profiles."""

import hashlib
import json
import math
import re
from datetime import datetime, timedelta
from pathlib import Path

from datarefine.gui.reports import _read
from datarefine.gui.snapshot import Stale, count, require
from datarefine.validation import EXPECTED_COLUMNS as NAMES

NUMBERS = ("Quantity", "Price")
TYPES = (
    "identifier text",
    "identifier text",
    "text",
    "whole number",
    "date and time",
    "number",
    "identifier text",
    "text",
)


def unique(pairs: list) -> dict:
    """Reject duplicate JSON keys rather than overwriting observations."""
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def load(root: Path) -> tuple[dict, dict]:
    """Load only raw dashboard inputs, checking hashes before accepting their data."""

    def read(name: str) -> dict:
        return json.loads(_read(root, name), object_pairs_hook=unique)

    run = read("pipeline/pipeline_run_summary.json")
    require(
        run["status"] == "completed" and run["artifact_validation_status"] == "passed"
    )
    hashes = {k: v for s in run["stages"] for k, v in s["output_artifacts"].items()}

    def verified(name: str) -> bytes:
        raw = _read(root, "quality/" + name)
        if hashlib.sha256(raw).hexdigest() != hashes["reports/quality/" + name]:
            raise Stale
        return raw

    raw = verified("quality_profile.json")
    verified("quality_profile.md")
    p = json.loads(raw, object_pairs_hook=unique)
    meta = json.loads(verified("dataset_metadata.json"), object_pairs_hook=unique)
    supplement = "reports/quality/profile_distributions.json"
    if supplement in hashes:
        doc = json.loads(verified("profile_distributions.json"), object_pairs_hook=unique)
    else:
        doc = read("quality/profile_distributions.json")
    d = doc["data"]
    require(
        set(d) == {"version", "profile", "source", "bins", "categories"}
        and set(d["bins"]) == set(NUMBERS)
    )
    require(type(d["version"]) is int and d["version"] == 1)
    encoded = json.dumps(d, sort_keys=True, allow_nan=False).encode()
    require(len(encoded) <= 64000)
    if not (
        doc["sha256"] == hashlib.sha256(encoded).hexdigest()
        and d["profile"] == hashlib.sha256(raw).hexdigest()
        and d["source"]
        == p["source_sha256"]
        == meta["generated_csv_sha256"]
        == run["source_sha256"]
        and re.fullmatch("[a-f0-9]{64}", d["source"])
        and run["processed_sha256"] != d["source"]
        and p["row_count"]
        == count(meta["combined_record_count"])
        == count(run["input_record_count"])
        and meta["dataset_name"] == "UCI Online Retail II"
        and (meta["conversion_status"] == "success" or (
            meta["conversion_status"]=="not_applicable"
            and meta.get("acquisition_method")=="monitored_snapshot"
            and meta.get("generation")==root.name))
        and tuple(meta["column_names"]) == NAMES
        and p["source_filename"]
        == meta["generated_csv_filename"]
        == "online_retail_ii.csv"
    ):
        raise Stale
    return p, d


def finite(x: float) -> float:
    """Check types before arithmetic, excluding booleans and nonfinite floats."""
    require(type(x) in (float, int) and math.isfinite(x) and abs(x) < 1e15)
    return x


def validate_number(name: str, p: dict, d: dict) -> None:
    """Reconcile signs, quartiles, fences, observed whiskers and bin populations."""
    s = p["extended"]["numeric_descriptive"][name]
    a = p[name.lower()]
    n = count(s["valid_count"])
    require(
        n == count(a["valid_count"]) == p["row_count"]
        and count(a["invalid_nonblank_count"]) == 0
    )
    lo, hi = finite(s["minimum"]), finite(s["maximum"])
    require(
        lo == finite(a["minimum"])
        and hi == finite(a["maximum"])
        and lo <= finite(s["mean"]) <= hi
        and finite(s["standard_deviation_sample"]) >= 0
    )
    q1, q2, q3 = [finite(s["quartiles"][key]) for key in ("q1", "q2", "q3")]
    low, high = finite(s["iqr_lower_fence"]), finite(s["iqr_upper_fence"])
    wl, wh = finite(s["lower_whisker"]), finite(s["upper_whisker"])
    require(
        lo <= wl <= q1 <= q2 <= q3 <= wh <= hi
        and low <= wl
        and wh <= high
        and q2 == finite(s["median"])
    )
    width = q3 - q1
    require(
        all(
            math.isclose(finite(x), y, abs_tol=1e-10)
            for x, y in (
                (s["iqr"], width),
                (low, q1 - 1.5 * width),
                (high, q3 + 1.5 * width),
            )
        )
    )
    require(
        count(a["negative_count"]) == count(s["negative"]["count"])
        and count(a["positive_count"]) == count(s["positive"]["count"])
        and count(a["zero_count"]) == count(s["zero_count"])
        and a["negative_count"] + a["positive_count"] + a["zero_count"] == n
    )
    b = d["bins"][name]
    require(set(b) == {"first", "last", "below", "above", "central", "linear"})
    require(finite(b["first"]) == wl and finite(b["last"]) == wh)
    outside = count(s["iqr_outlier_count"])
    require(count(b["below"]) + count(b["above"]) == outside < n)
    require((b["below"] > 0) == (lo < low) and (b["above"] > 0) == (hi > high))
    for hist, size, start, end, pop in (
        (
            s["signed_log1p_histogram"],
            80,
            math.copysign(math.log1p(abs(lo)), lo),
            math.log1p(hi),
            n,
        ),
        (b["linear"], 80, lo, hi, n),
        (b["central"], 36, low, high, n - outside),
    ):
        require(isinstance(hist["edges"], list) and isinstance(hist["counts"], list))
        edges = hist["edges"]
        require(len(edges) == size + 1 and len(hist["counts"]) == size and end > start)
        require(
            all(
                math.isclose(finite(x), start + (end - start) * i / size, abs_tol=1e-9)
                for i, x in enumerate(edges)
            )
        )
        require(sum(map(count, hist["counts"])) == pop)
    # Inlier extrema must lie in the first and last occupied central bins.
    central = b["central"]
    used = [i for i, x in enumerate(central["counts"]) if x]
    edges = central["edges"]
    for x, i in ((wl, used[0]), (wh, used[-1])):
        require(edges[i] <= x <= edges[i + 1])


def validate(p: dict, d: dict) -> None:
    """Check the specific eight-column retail schema and aggregate identities."""
    n = count(p["row_count"])
    e = p["extended"]
    require(
        0 < n == count(e["row_count_check"])
        and count(p["column_count"]) == len(NAMES)
        and tuple(p["column_names"]) == NAMES
    )
    stamp = datetime.fromisoformat(p["profiled_at_utc"])
    require(
        stamp.utcoffset() == timedelta(0) and stamp.isoformat() == p["profiled_at_utc"]
    )
    m = p["blank_cells_per_column"]
    u = p["distinct_nonblank_values_per_column"]
    require(
        set(m) == set(u) == set(NAMES)
        and p["logical_types"] == dict(zip(NAMES, TYPES, strict=True))
    )
    for k in NAMES:
        require(
            e["observed_csv_read_dtypes"][k] == "string"
            and 0 < count(u[k]) <= n - count(m[k])
        )
        rate = finite(e["blank_percent_of_rows_per_column"][k])
        require(0 <= rate <= 100 and math.isclose(rate, 100 * m[k] / n, abs_tol=1e-8))
        if k not in ("Customer ID", "Description"):
            require(m[k] == 0)
    both = count(e["rows_with_multiple_blank_fields"])
    require(
        both <= min(m["Customer ID"], m["Description"])
        and sum(m.values()) - both == count(p["rows_with_any_blank"]) <= n
        and count(p["rows_with_all_blank"]) == 0
    )
    b = e["business_integrity"]
    for key, name in zip(
        (
            "unique_invoices",
            "unique_stock_codes",
            "unique_identifiable_customers",
            "unique_countries",
        ),
        ("Invoice", "StockCode", "Customer ID", "Country"),
        strict=True,
    ):
        require(count(b[key]) == u[name])
    pairs = count(b["repeated_invoice_stock_pairs"])
    members = count(b["rows_in_repeated_invoice_stock_pairs"])
    require(
        2 * pairs <= members <= n
        and members - pairs
        == count(b["extra_rows_in_repeated_invoice_stock_pairs"])
        >= count(p["duplicate_rows_after_first"])
    )
    require(
        p["duplicate_method"] == "Exact match across all eight serialized CSV fields"
    )
    for name in NUMBERS:
        validate_number(name, p, d)
    overlap = b["cancellation_negative_quantity_overlap"]
    joint = count(overlap["c_prefix_and_negative_quantity"])
    require(
        joint + count(overlap["c_prefix_without_negative_quantity"])
        == count(p["invoice_c_prefix_rows"])
        <= n
        and joint + count(overlap["negative_quantity_without_c_prefix"])
        == p["quantity"]["negative_count"]
    )
    require(count(b["nonstandard_stock_code_rows"]) <= n)
    text = e["text_quality"]
    for key in (
        "leading_or_trailing_whitespace_rows_by_column",
        "repeated_internal_whitespace_rows_by_column",
        "placeholder_rows_by_column",
    ):
        require(count(text[key]["Description"]) <= n - m["Description"])
    require(
        count(text["capitalization_variant_groups"]["Description"]) <= u["Description"]
        and count(text["stock_codes_with_multiple_nonblank_descriptions"])
        <= u["StockCode"]
    )
    date = p["invoice_date"]
    start, end = [datetime.fromisoformat(date[k]) for k in ("earliest", "latest")]
    require(start.tzinfo is None and end.tzinfo is None and start <= end)
    require(start.isoformat() == date["earliest"] and end.isoformat() == date["latest"])
    valid = count(date["valid_count"])
    require(valid + count(date["invalid_nonblank_count"]) == n)
    time = e["date_analysis"]
    months = time["monthly_row_counts"]
    hours = time["hourly_row_counts"]
    first = start.year * 12 + start.month - 1
    last = end.year * 12 + end.month - 1
    require(
        last - first < 120
        and sorted(months)
        == [f"{i // 12:04}-{i % 12 + 1:02}" for i in range(first, last + 1)]
    )
    require(
        set(hours) == {str(i) for i in range(24)}
        and sum(map(count, hours.values())) == sum(map(count, months.values())) == valid
    )
    cats = d["categories"]
    require(set(cats) == {"Country", "Description", "StockCode", "Invoice"})
    for name, c in cats.items():
        top = c["top"]
        require(
            isinstance(top, list)
            and all(isinstance(row, list) and len(row) == 2 for row in top)
        )
        require(
            count(c["total"]) == n - m[name]
            and count(c["distinct"]) == u[name]
            and len(top) == min(8, u[name])
        )
        require(len({label for label, _ in top}) == len(top))
        for label, value in top:
            require(
                bool(re.fullmatch(r"[A-Za-z0-9 .&'()/-]{1,48}", label))
                and not re.search(r"[A-Za-z0-9]{25,}", label)
                and count(value) > 0
            )
            if name == "Invoice":
                require(bool(re.fullmatch("[AC]?[0-9]{6}", label)))
        values = [v for _, v in top]
        require(
            values == sorted(values, reverse=True)
            and sum(values) + u[name] - len(top) <= c["total"]
        )
    require(
        cats["Country"]["top"]
        == [[c["country"], c["rows"]] for c in b["top_countries_by_row_count"][:8]]
    )
