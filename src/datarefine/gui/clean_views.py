"""Project only approved historical facts into the cleaning dashboard."""

from pathlib import Path

from datarefine.audit import percentage
from datarefine.currency import sterling
from datarefine.gui import clean_data, profile_data
from datarefine.gui.snapshot import duration

GROUPS = {
    "Validation": (
        "source_validation",
        "essential_validation",
        "numeric_validation",
        "output_validation",
    ),
    "Normalization": (
        "description_mapping",
        "text_standardization",
        "date_standardization",
        "description_recovery",
    ),
    "Signals": (
        "exact_duplicates",
        "business_classification",
        "outlier_flagging",
        "duplicate_policy",
    ),
    "Protection": ("lineage", "customer_pseudonymization"),
}
CLASS_INFO = {
    "sale_candidate": "Positive units and price on a standard code without a cancellation prefix. Candidate sales do not establish accounting revenue.",
    "cancellation_candidate": "C-prefixed invoice with negative units and positive price. Reversals can be legitimate.",
    "zero_price_event": "Nonzero quantity at zero price. Stock movements and adjustments need context.",
    "ambiguous_event": "A positive-quantity cancellation marker or an administrative candidate that needs review.",
    "negative_price_adjustment": "Negative price takes precedence over the other event tests.",
    "zero_quantity_event": "Zero units after the negative-price check.",
    "non_cancellation_negative_quantity": "Negative units at a positive price without a C prefix.",
}


def plot(title: str, kind: str, rows: list, **extra: object) -> dict:
    """Build a small local chart descriptor."""
    return {"title": title, "kind": kind, "rows": rows, **extra}


def section(
    name: str,
    title: str,
    note: str,
    cards: tuple = (),
    plots: tuple = (),
    headers: tuple = (),
    rows: tuple | list = (),
) -> dict:
    """Keep precise textual amounts for labels and export."""
    return {
        "name": name,
        "title": title,
        "note": note,
        "cards": [[k, str(v)] for k, v in cards],
        "plots": list(plots),
        "headers": list(headers),
        "rows": list(rows),
    }


def project(d: dict, p: dict, log: list, comparison: list) -> dict:
    """Represent audited facts, never replay transformations."""
    a, c, b, z, f = [
        d[k]
        for k in (
            "cleaning_summary",
            "cleaning_operations",
            "database_reconciliation",
            "duplicate_policy_comparison",
            "cleaned_profile",
        )
    ]
    n = c["input_rows"]
    kept = c["retained_rows"]
    m = a["missing_values"]
    before, after, recovered = (
        m["descriptions_before"],
        m["descriptions_after"],
        m["descriptions_recovered"],
    )
    missing = m["missing_customer_after"]
    q, pr = c["quantity_outliers"], c["price_outliers"]
    changed = a["text_quality"]["raw_rows_requiring_normalization"]
    dupe = c["duplicate_flags"]
    values = a["financial_reconciliation"]
    raw = values["raw_valid_signed_line_amount"]
    processed = values["processed_signed_line_amount"]
    difference = values["difference"]
    alt = z["remove"]
    run = c["cleaning_run_id"][:10]
    capture = c["generated_at_utc"][:19].replace("T", " ") + " UTC"
    operations = []
    for step in log:
        name = step["operation_name"]
        group = next(k for k, v in GROUPS.items() if name in v)
        operations.append(
            {
                "id": step["step_number"],
                "name": name,
                "group": group,
                "field": step["affected_column"],
                "rule": step["applied_cleaning_rule"],
                "reason": step["transformation_justification"],
                "issue": step["detected_issue"],
                "stamp": step["timestamp_utc"],
                "seconds": step["execution_duration_seconds"],
                **{
                    key: step["rows_" + key]
                    for key in (
                        "before",
                        "after",
                        "affected",
                        "modified",
                        "flagged",
                        "removed",
                        "quarantined",
                    )
                },
            }
        )
    sections = []
    add = sections.append
    add(
        section(
            "Overview",
            "Cleaning results",
            f"Metadata captured {capture}   ·   Cleaning {duration(c['execution_duration_seconds'])}   ·   Audit {duration(a['audit_execution_duration_seconds'])}",
            (
                ("Input lines", n),
                ("Processed", kept),
                ("Retention %", a["retention_percentage"]),
                ("Recovered", recovered),
                ("Recovery %", percentage(recovered, before) or ""),
                ("Text normalized", changed),
                ("Duplicates flagged", dupe),
                ("Difference · exact", difference),
            ),
            (
                plot(
                    "Review signals",
                    "bars",
                    [
                        ["Normalized text", changed],
                        ["Quantity flags", q],
                        ["Price flags", pr],
                        ["Exact repeats", dupe],
                        ["Recovered", recovered],
                    ],
                    base=n,
                ),
                plot(
                    "Population",
                    "bars",
                    [
                        ["Input", n],
                        ["Retained", kept],
                        ["Removed", c["removed_rows"]],
                        ["Quarantined", c["quarantined_rows"]],
                    ],
                    base=n,
                ),
            ),
            ("Historical snapshot", "Verified evidence"),
            [
                [
                    "Audit captured",
                    a["audit_timestamp_utc"][:19].replace("T", " ") + " UTC",
                ],
                ["Operations", str(len(log)) + " · affected lines can overlap"],
                [
                    "Disposition",
                    f"{c['removed_rows']:,} removed · {c['quarantined_rows']:,} quarantined",
                ],
            ],
        )
    )

    def pair(label: str, x: int, y: int) -> list:
        return [label, x, y]

    names = [
        "Records",
        "Blank descriptions",
        "Absent IDs",
        "Text issues",
        "Exact repeats",
        "Invalid dates",
        "Invalid numbers",
        "Quantity flags",
        "Price flags",
        "Direct IDs",
        "Signed amount (GBP)",
    ]
    table = [
        [
            label,
            row["raw_value"],
            row["processed_value"],
            row["absolute_change"],
            row["percentage_change"] + "%" if row["percentage_change"] else "Undefined",
        ]
        for label, row in zip(names, comparison, strict=True)
    ]
    original_complete = n - a["validation_results"]["raw_invalid_essential_rows"]
    processed_complete = kept - f["invalid_essential_field_rows"]
    delta = processed_complete - original_complete
    table.insert(
        1,
        [
            "Essential complete",
            str(original_complete),
            str(processed_complete),
            str(delta),
            f"{delta * 100 / original_complete:.2f}%"
            if original_complete
            else "Undefined",
        ],
    )
    add(
        section(
            "Comparison",
            "Before and after",
            f"Population {n:,} lines. Change = processed − raw. Relative change uses the original measure. A zero base is undefined. Direct IDs are replaced, missing IDs remain blank.",
            plots=(
                plot(
                    "Completeness",
                    "grouped",
                    [
                        pair("Descriptions blank", before, after),
                        pair("Customer ID blank", missing, missing),
                    ],
                ),
                plot(
                    "Flags",
                    "grouped",
                    [
                        pair("Exact repeats", dupe, dupe),
                        pair("Quantity", q, q),
                        pair("Price", pr, pr),
                    ],
                ),
                plot(
                    "Text",
                    "grouped",
                    [
                        pair(
                            "Needs normalization",
                            changed,
                            a["text_quality"]["processed_rows_requiring_normalization"],
                        )
                    ],
                ),
            ),
            headers=("Metric", "Raw", "Processed", "Change", "Relative"),
            rows=table,
        )
    )
    timing = "Timestamps record metadata capture after cleaning. Durations are measured engine intervals. Counts may overlap across operations."
    add(section("Operations", "Operation timeline", timing))
    add(
        section(
            "Recovery",
            "Description recovery",
            "Only product-like stock codes with one consistent observed description qualify. Fills are inferred. Unresolved descriptions stay blank and missing IDs are never invented.",
            (
                ("Originally blank", before),
                ("Recovered", recovered),
                ("Unresolved", after),
                ("Recovered %", percentage(recovered, before) or ""),
            ),
            (
                plot(
                    "Outcome",
                    "ring",
                    [["Recovered", recovered], ["Unresolved", after]],
                    base=before,
                    population="Original blanks",
                ),
                plot("Waterfall", "fall", [before, recovered, after]),
                plot("Blank lines", "grouped", [pair("Description", before, after)]),
            ),
            ("Measure", "Count", "Population", "Share"),
            [
                [
                    "Unresolved",
                    f"{after:,}",
                    "Original blanks",
                    percentage(after, before) + "%" if before else "Undefined",
                ],
                [
                    "Customer ID present",
                    f"{n - missing:,}",
                    "Input lines",
                    percentage(n - missing, n) + "%",
                ],
                [
                    "Missing ID retained",
                    f"{missing:,}",
                    "Input lines",
                    percentage(missing, n) + "%",
                ],
            ],
        )
    )
    add(
        section(
            "Duplicates",
            "Exact duplicate policy",
            "Flag retains exact eight-field repeats after the first occurrence. Remove is a historical simulation. Error stops on detection and produces no completed dataset.",
            (
                ("Flag · retained", kept),
                ("Flag · removed", c["removed_rows"]),
                ("Remove · retained", alt["rows"]),
                ("Remove · excluded", dupe),
            ),
            (
                plot(
                    "Retention",
                    "grouped",
                    [
                        pair("Retained", kept, alt["rows"]),
                        pair("Removed", c["removed_rows"], dupe),
                    ],
                    legends=["Flag · actual", "Remove · simulated"],
                ),
            ),
            ("Policy", "Retention", "Signed amount (GBP)", "Reduction (GBP)"),
            [
                [
                    "Flag · actual",
                    a["retention_percentage"] + "%",
                    processed,
                    difference,
                ],
                [
                    "Remove · simulated",
                    percentage(alt["rows"], n) + "%",
                    alt["signed_line_amount_total"],
                    z["difference_signed_line_amount"],
                ],
                ["Error · stop", "Not available", "Not available", "Not available"],
            ],
        )
    )
    text = p["extended"]["text_quality"]
    fields = c["text_changed_rows_by_column"]
    changes = [
        [k, fields[k]]
        for k in ("Description", "StockCode", "Country", "Invoice")
        if k in fields
    ]
    add(
        section(
            "Text",
            "Text normalization",
            "One standardization operation can change several fields per line. Whitespace signals overlap. Country and invoice text are trimmed. Capitalization and placeholder flags require context.",
            (
                ("Affected lines", changed),
                ("Affected %", percentage(changed, n)),
                ("Field edits", sum(fields.values())),
                (
                    "Remaining",
                    a["text_quality"]["processed_rows_requiring_normalization"],
                ),
            ),
            (
                plot("Changed fields", "bars", changes, base=n),
                plot(
                    "Raw description",
                    "bars",
                    [
                        [label, text[key]["Description"]]
                        for label, key in zip(
                            ("Outer spaces", "Repeated spaces", "Placeholders"),
                            (
                                "leading_or_trailing_whitespace_rows_by_column",
                                "repeated_internal_whitespace_rows_by_column",
                                "placeholder_rows_by_column",
                            ),
                            strict=True,
                        )
                    ],
                    base=n,
                ),
            ),
            ("Measure", "Value"),
            [[k + " edits", f"{v:,}"] for k, v in changes]
            + [
                [
                    "Country edits",
                    "No changes recorded"
                    if "Country" not in fields
                    else str(fields["Country"]),
                ],
                [
                    "Capitalization variant groups",
                    str(text["capitalization_variant_groups"]["Description"]),
                ],
                ["Illustration · synthetic", "  BLUE   MUG   →   BLUE MUG"],
            ],
        )
    )
    classes = [
        [key, c["classification_counts"][key]]
        for key in CLASS_INFO
        if key in c["classification_counts"]
    ]
    class_rows = [[key.replace("_", " ").capitalize(), v] for key, v in classes]
    add(
        section(
            "Classes",
            "Transaction classification",
            f"Exactly one label per processed line. {kept:,} lines reconcile. Select a category for its rule. Independent quality flags can overlap.",
            plots=(
                plot("Composition", "ring", class_rows, base=kept),
                plot("Counts", "bars", class_rows, base=kept),
            ),
            headers=("Classification", "Processed lines", "Share"),
            rows=[
                [
                    k,
                    f"{v:,}",
                    percentage(v, kept) + "%"
                    if not v or 100 * v / kept >= 0.01
                    else "<0.01%",
                ]
                for k, v in class_rows
            ],
        )
    )
    joint = a["transformation_level_counts"]["outlier_flagging"]["rows_affected"]
    stats = p["extended"]["numeric_descriptive"]
    add(
        section(
            "Outliers",
            "Preserved statistical extremes",
            "Full raw quartiles define Q1 − 1.5 × IQR and Q3 + 1.5 × IQR. Outside values are flagged without clipping. Large purchases and reversals can be legitimate. The engine counts each affected line once.",
            (
                ("Quantity", q),
                ("Price", pr),
                ("Either flag", joint),
                ("Both flags", q + pr - joint),
            ),
            (
                plot("Rates", "bars", [["Quantity", q], ["Price", pr]], base=kept),
                plot(
                    "Flagged vs clear",
                    "split",
                    [["Quantity", q], ["Price", pr]],
                    base=kept,
                ),
            ),
            ("Field", "Lower fence", "Upper fence", "Flagged", "Clear"),
            [
                [
                    k,
                    sterling(s["iqr_lower_fence"]) if k == "Price" else f"{s['iqr_lower_fence']:.3f}",
                    sterling(s["iqr_upper_fence"]) if k == "Price" else f"{s['iqr_upper_fence']:.3f}",
                    percentage(s["iqr_outlier_count"], kept) + "%",
                    f"{kept - s['iqr_outlier_count']:,}",
                ]
                for k, s in stats.items()
                if k in ("Quantity", "Price")
            ],
        )
    )
    add(
        section(
            "Privacy",
            "Privacy and data lineage",
            "Only present IDs are transformed. Missing IDs stay null. Deterministic keys allow linkage, so pseudonymized data still needs protection. Stage order is conceptual.",
            (
                ("Distinct keys", c["distinct_customer_keys"]),
                ("Missing IDs", missing),
                ("Present %", percentage(n - missing, n)),
                ("Unique line IDs", f["unique_lineage_identifiers"]),
            ),
            headers=("Audit check", "Evidence"),
            rows=[
                ["Original identifier column", "Absent from processed schema"],
                ["Transformation", f"{n - missing:,} nonblank identifiers replaced"],
                ["Source positions", "Reconciled · unique output lineage"],
            ],
        )
    )
    db = b["database_financial"]["signed"]
    add(
        section(
            "Financial",
            "Signed amount reconciliation",
            "GBP (£) across all lines. Decimal arithmetic verifies the signed bridge. These figures do not establish accounting revenue. The alternative removal impact is separate.",
            (
                ("Raw · exact", raw),
                ("Processed · exact", processed),
                ("Database · exact", db),
                ("Difference · exact", difference),
            ),
            (
                plot(
                    "Production",
                    "amounts",
                    [["Raw", raw], ["Processed", processed], ["PostgreSQL", db]],
                ),
            ),
            ("Bridge", "GBP (£)"),
            [
                ["Raw − processed − removed − quarantined", difference],
                ["Database difference · verified", b["financial_difference"]],
                ["Simulated remove · signed amount", alt["signed_line_amount_total"]],
                ["Simulated reduction vs flag", z["difference_signed_line_amount"]],
            ],
        )
    )
    add(
        section(
            "Audit",
            "Audit explorer",
            timing + " CSV export includes only matching operations.",
        )
    )
    lineage = [
        ["Excel workbook", "Source metadata"],
        ["Raw CSV", f"{n:,} lines · " + p["source_sha256"][:10]],
        ["Raw profiling", "Profile verified"],
        ["Normalization", f"{changed:,} lines"],
        ["Duplicate and anomaly flags", f"{dupe:,} repeats"],
        ["Customer pseudonymization", f"{n - missing:,} present"],
        ["Processed CSV", f"{kept:,} lines · " + c["processed_sha256"][:10]],
        ["Independent audit", "Passed · " + a["audit_run_id"][:10]],
        ["PostgreSQL", f"{b['database_rows']:,} lines · " + b["run_id"][:10]],
        ["Analytical outputs", "Summary verified"],
    ]
    reports = [
        [
            "cleaning_operations.json",
            f"{len(log)} registered operations · {duration(c['execution_duration_seconds'])}",
        ],
        ["cleaning_log.csv", f"{len(log)} matched entries · shared capture time"],
        [
            "cleaning_summary.json",
            "Passed · " + duration(a["audit_execution_duration_seconds"]),
        ],
        ["cleaned_profile.json", f"{kept:,} retained · {after:,} unresolved"],
        ["before_after_comparison.csv", f"{len(comparison)} measures reconciled"],
        [
            "duplicate_policy_comparison.json",
            "Remove impact · " + sterling(z["difference_signed_line_amount"]),
        ],
        ["database_reconciliation.json", "Difference · " + sterling(b["financial_difference"])],
        ["database_load_summary.json", f"{b['database_rows']:,} loaded"],
        ["data_quality_report.md", "Companion document · hash checked"],
    ]
    return {
        "sections": sections,
        "operations": operations,
        "run": run,
        "stamp": capture,
        "policy": c["duplicate_policy"],
        "lineage": lineage,
        "rules": [CLASS_INFO[key] for key, _ in classes],
        "reports": reports,
        "audit": a["audit_run_id"][:10],
    }


def clean_snapshot(root: Path) -> dict:
    """Build one checked raw-to-database projection, never touching transaction files."""
    p, s = profile_data.load(root)
    profile_data.validate(p, s)
    d = clean_data.checked(clean_data.read_files(root))
    log, comparison = clean_data.validate(d, p)
    return project(d, p, log, comparison)
