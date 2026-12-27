"""Project validated statistics into bounded, presentation-only chart models."""

from pathlib import Path

from datarefine.gui.profile_data import NAMES, NUMBERS, TYPES, load, validate


def rate(k: int, n: int) -> str:
    """Report small nonzero proportions without rounding them down to zero."""
    return "<0.01%" if 0 < 100 * k / n < 0.01 else f"{100 * k / n:.2f}%"


def chart(title: str, kind: str, rows: list, note: str, **extra: object) -> dict:
    """Only data and known chart kinds cross the local document boundary."""
    return {"title": title, "kind": kind, "rows": rows, "note": note, **extra}


def numeric(name: str, p: dict, d: dict) -> tuple[dict, dict]:
    """Share summary rows between distribution, outlier and column views."""
    s = p["extended"]["numeric_descriptive"][name]
    a = d["bins"][name]
    q = s["quartiles"]
    box = [s["lower_whisker"], q["q1"], s["median"], q["q3"], s["upper_whisker"]]
    fences = [s["iqr_lower_fence"], s["iqr_upper_fence"]]
    n = s["valid_count"]
    out = s["iqr_outlier_count"]
    rows = [
        ["Valid", f"{n:,}"],
        ["Missing", str(p["blank_cells_per_column"][name])],
        ["Minimum", s["minimum"]],
        ["Maximum", s["maximum"]],
        ["Mean", s["mean"]],
        ["Sample SD", s["standard_deviation_sample"]],
        ["Q1", q["q1"]],
        ["Median", s["median"]],
        ["Q3", q["q3"]],
        ["IQR", s["iqr"]],
        ["Lower fence", fences[0]],
        ["Upper fence", fences[1]],
        ["Low whisker", box[0]],
        ["High whisker", box[-1]],
        ["Below", f"{a['below']:,}"],
        ["Above", f"{a['above']:,}"],
        ["Flagged", f"{out:,}"],
        ["Flagged share", rate(out, n)],
    ]
    unit = "units per line" if name == "Quantity" else "GBP (£) per item"
    note = f"{name} · {unit}. All valid lines. Linear quartiles, sample SD (n − 1). Display rounds to 3 decimals."
    hist = s["signed_log1p_histogram"]
    modes = [
        {k: h[k] for k in ("counts", "edges")}
        for h in (hist, a["linear"], a["central"])
    ]
    return (
        chart(
            name,
            "hist",
            [],
            note + " Signed scale uses sign(x) × ln(1 + |x|).",
            modes=modes,
            sterling=name == "Price",
            stats=rows,
        ),
        chart(
            name,
            "box",
            box,
            note
            + " Whiskers are observed inliers. Dashed lines mark fences. Individual outliers are omitted.",
            fences=fences,
            sterling=name == "Price",
            stats=rows,
        ),
    )


def project(p: dict, d: dict) -> dict:
    """Create sections from raw data only. Exclude unrelated report text and keys."""
    e = p["extended"]
    b = e["business_integrity"]
    n = p["row_count"]
    m = p["blank_cells_per_column"]
    u = p["distinct_nonblank_values_per_column"]
    desc, cust = m["Description"], m["Customer ID"]
    both = e["rows_with_multiple_blank_fields"]
    any_blank = p["rows_with_any_blank"]
    dup = p["duplicate_rows_after_first"]
    groups = b["repeated_invoice_stock_pairs"]
    members = b["rows_in_repeated_invoice_stock_pairs"]
    time = e["date_analysis"]
    dates = p["invoice_date"]
    period = "   →   ".join(dates[k].replace("T", " ") for k in ("earliest", "latest"))
    freq = {}
    for key, c in d["categories"].items():
        rows = c["top"] + [["Other", c["total"] - sum(x[1] for x in c["top"])]]
        freq[key] = chart(
            key,
            "bars",
            rows,
            f"Top eight by raw transaction lines plus all other values. Shares use {c['total']:,} nonblank lines.",
            base=c["total"],
        )
    hist, boxes = zip(*(numeric(name, p, d) for name in NUMBERS), strict=True)
    outs = [e["numeric_descriptive"][k]["iqr_outlier_count"] for k in NUMBERS]
    miss = [[k, m[k]] for k in NAMES]
    missing_note = "Empty CSV fields only. Anonymous lines still support product analysis. Missing descriptions limit text analysis."
    missing = [
        chart("Blanks", "bars", miss, missing_note, base=n),
        chart(
            "Completeness",
            "stack",
            miss,
            "Missing and present lines partition each column. Hover to inspect counts.",
            base=n,
        ),
        chart(
            "Joint matrix",
            "heat",
            [n - any_blank, cust - both, desc - both, both],
            "Each cell counts one combination of customer ID and description missingness across all raw lines. No other column has blanks.",
            base=n,
        ),
    ]
    duplicate = [
        chart(
            "Exact rows",
            "donut",
            [["First or unique", n - dup], ["Repeated", dup]],
            "All eight serialized fields match. Only occurrences after the first count as repeats. The default policy retains and flags them.",
        ),
        chart(
            "Key recurrence",
            "bars",
            [
                ["Exact repeats", dup],
                ["Repeated pairs", groups],
                ["Lines in pairs", members],
            ],
            "A pair is one invoice and stock code. Multiple lines may be legitimate. Group and line counts overlap and must not be added.",
        ),
    ]
    date_note = f"{dates['valid_count']:,} valid timestamps · {dates['invalid_nonblank_count']:,} invalid. Source timezone unspecified. Counts measure transaction lines."
    temporal = [
        chart(
            "Monthly",
            "area",
            [[k, v] for k, v in sorted(time["monthly_row_counts"].items())],
            date_note + " Asterisks mark the partial boundary months.",
        ),
        chart(
            "Hourly",
            "hour",
            [[f"{i:02}:00", time["hourly_row_counts"][str(i)]] for i in range(24)],
            date_note,
        ),
    ]
    overlaps = b["cancellation_negative_quantity_overlap"]
    signals = [
        ["Negative quantity", p["quantity"]["negative_count"]],
        ["Zero price", p["price"]["zero_count"]],
        ["Negative price", p["price"]["negative_count"]],
        ["C prefix", p["invoice_c_prefix_rows"]],
        ["C and negative", overlaps["c_prefix_and_negative_quantity"]],
        ["Negative, no C", overlaps["negative_quantity_without_c_prefix"]],
        ["Nonstandard code", b["nonstandard_stock_code_rows"]],
    ]
    anomalies = chart(
        "Signals",
        "bars",
        signals,
        "Overlapping review signals. Negative amounts can be adjustments. Nonstandard raw codes are possible administrative entries, not proof of fees.",
        base=n,
    )
    t = e["text_quality"]
    issues = [
        [
            "Outer whitespace",
            t["leading_or_trailing_whitespace_rows_by_column"]["Description"],
        ],
        [
            "Repeated spaces",
            t["repeated_internal_whitespace_rows_by_column"]["Description"],
        ],
        ["Placeholders", t["placeholder_rows_by_column"]["Description"]],
    ]
    variants = t["capitalization_variant_groups"]["Description"]
    multi = t["stock_codes_with_multiple_nonblank_descriptions"]
    text_note = f"{variants:,} capitalization variant groups. {multi:,} stock codes have multiple nonblank descriptions. Whitespace and placeholder flags may overlap."
    texts = chart("Text", "bars", issues, text_note, base=n)
    errors = dates["invalid_nonblank_count"]
    quality = [
        ["Completeness", any_blank, n, "Lines with blanks"],
        ["Date validity", errors, n, "Invalid dates"],
        ["Uniqueness", dup, n, "Exact repeats"],
        ["Consistency", multi, u["StockCode"], "Codes with varying text"],
        ["Normalization", issues[0][1], n, "Outer spaces"],
        ["Quantity", outs[0], n, "IQR screening"],
        ["Price", outs[1], n, "IQR screening"],
    ]
    assessment = [
        [key, f"{v:,} / {total:,}", rate(v, total), label, "Review" if v else "Clear"]
        for key, v, total, label in quality
    ]
    assessment.append(["Accuracy", "—", "—", "Needs ground truth", "Not assessed"])
    warnings = [
        f"{groups:,} recurring invoice / stock pairs.",
        f"{multi:,} codes with multiple descriptions. {b['nonstandard_stock_code_rows']:,} lines with nonstandard codes.",
        f"{issues[0][1]:,} outer spaces · {issues[1][1]:,} repeated spaces · {issues[2][1]:,} placeholders · {variants:,} capitalization groups.",
        "Bulk orders and reversals can be extreme.",
        date_note,
        "Negative prices may be adjustments.",
        "Identifiers are excluded. Unidentified transactions still support aggregate analysis.",
        "Country counts describe lines, not monetary concentration.",
    ]
    columns = []
    for i, k in enumerate(NAMES):
        detail = (
            hist[0]
            if i == 3
            else hist[1]
            if i == 5
            else temporal[0]
            if i == 4
            else freq.get(k)
        )
        columns.append(
            {
                "name": k,
                "logical": TYPES[i],
                "valid": n - m[k],
                "blank": m[k],
                "missing": rate(m[k], n),
                "distinct": u[k],
                "unique": rate(u[k], n - m[k]),
                "warning": warnings[i],
                "chart": detail,
            }
        )
    return {
        "total": n,
        "period": period,
        "stamp": p["profiled_at_utc"][:19].replace("T", " ") + " UTC",
        "columns": columns,
        "assessment": assessment,
        "cards": [
            [n, len(NAMES), cust, desc, dup, *outs, u["Country"]],
            [sum(m.values()), any_blank, both, n - any_blank],
            [dup, n - dup, groups, members],
            [],
            [
                outs[0],
                round(100 * outs[0] / n, 2),
                outs[1],
                round(100 * outs[1] / n, 2),
            ],
            [],
            [],
            [],
        ],
        "sections": [
            [freq["Country"], anomalies],
            missing,
            duplicate,
            list(hist),
            [
                *boxes,
                chart(
                    "Rates",
                    "bars",
                    list(zip(NUMBERS, outs, strict=True)),
                    "Both measures use all valid lines. One transaction can trigger both flags.",
                    base=n,
                ),
            ],
            [],
            temporal,
            [anomalies, texts],
        ],
        "reports": [
            [
                "quality_profile.json",
                f"{n:,} raw lines · {len(NAMES)} columns · {dup:,} repeats",
            ],
            ["quality_profile.md", "Companion report · checksum verified"],
            [
                "dataset_metadata.json",
                f"Verified CSV · {n:,} lines · {len(NAMES)} fields",
            ],
            ["profile_distributions.json", "80 full bins · 36 central bins per field"],
        ],
    }


def profile_snapshot(root: Path) -> dict:
    """Publish a fresh projection only after every check succeeds."""
    p, d = load(root)
    validate(p, d)
    return project(p, d)
