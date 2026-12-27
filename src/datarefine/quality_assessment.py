"""Render tentative cleaning guidance from observed aggregate quality metrics."""


def render_assessment(profile: dict[str, object]) -> str:
    """Create an issue-by-issue assessment without raw transaction values."""

    rows = profile["row_count"]
    text = profile["extended"]["text_quality"]
    business = profile["extended"]["business_integrity"]
    numeric = profile["extended"]["numeric_descriptive"]
    overlap = business["cancellation_negative_quantity_overlap"]
    zero = business["zero_price_characteristics"]
    negative = business["negative_price_characteristics"]
    issues = [
        (
            "DQ-01", "Customer ID", profile["blank_cells_per_column"]["Customer ID"], "High",
            "Customer identifier is blank.",
            "Customer-level retention and cohort measures cannot identify these rows.",
            "Retain for transaction-level analysis; exclude only from metrics requiring a known customer. Do not invent an ID.",
            "A transaction can still have an invoice, product, quantity, price, and date without a customer ID.",
            "Whether an external system can recover the customer is unknown.",
        ),
        (
            "DQ-02", "Description", profile["blank_cells_per_column"]["Description"], "Medium",
            "Product description is blank.",
            "Product-name reporting may be incomplete.",
            "Review stock-code mappings; fill only where a validated, stable single description exists, retaining lineage.",
            f"{text['blank_description_rows_with_single_observed_stock_description']:,} blank rows have one observed nonblank description for their stock code.",
            "A single observed mapping does not prove historical correctness.",
        ),
        (
            "DQ-03", "All eight columns", profile["duplicate_rows_after_first"], "Medium",
            "An entire serialized transaction row repeats after an earlier occurrence.",
            "Unexamined removal could understate sales volume or remove legitimate repeated purchases.",
            "Keep all rows until invoice-line semantics or external keys establish a deduplication rule.",
            "The count is based on exact equality of all eight CSV fields.",
            "The dataset has no unique line identifier to prove whether repeats are errors.",
        ),
        (
            "DQ-04", "Quantity", profile["quantity"]["negative_count"], "High",
            "Quantity is negative.",
            "Returns, cancellations, and adjustments can affect revenue and unit metrics differently.",
            "Separate event categories using invoice prefix and business context; preserve all source rows.",
            f"{overlap['c_prefix_and_negative_quantity']:,} negative-quantity rows have a C-prefix invoice; {overlap['negative_quantity_without_c_prefix']:,} do not.",
            "A C prefix and a negative quantity do not by themselves prove the event subtype.",
        ),
        (
            "DQ-05", "Price", profile["price"]["zero_count"], "Medium",
            "Unit price is zero.",
            "Free products, administration, or data errors may distort revenue and product metrics.",
            "Keep and label zero-price lines for review; decide metric inclusion by documented use case.",
            f"Among zero-price rows, {zero['blank_description_rows']:,} lack descriptions and {zero['negative_quantity_rows']:,} have negative quantity.",
            "The dataset alone does not distinguish gifts from administrative or erroneous entries.",
        ),
        (
            "DQ-06", "Price", profile["price"]["negative_count"], "Medium",
            "Unit price is negative.",
            "Financial adjustments may be mistaken for merchandise sales.",
            "Review invoice and stock-code context; keep these lines in a separate analytical category until validated.",
            f"All {negative['blank_customer_id_rows']:,} negative-price rows have a blank customer ID.",
            "The available fields do not establish whether these are valid adjustments.",
        ),
        (
            "DQ-07", "Description", text["leading_or_trailing_whitespace_rows_by_column"]["Description"], "Medium",
            "Description has leading or trailing whitespace.",
            "Unnormalized labels can split product groups or cause failed joins.",
            "If approved, normalize a derived description field and log the change; retain the raw text.",
            "Whitespace is measured against the unmodified CSV string.",
            "Whitespace may be intentional in rare descriptions; no rows have been changed.",
        ),
        (
            "DQ-08", "StockCode / Description", text["rows_with_stock_code_having_multiple_descriptions"], "Medium",
            "Stock code has more than one observed nonblank description.",
            "A blind description fill or product grouping can mislabel transactions.",
            "Review code-level histories and only use unambiguous mappings for any later fill.",
            f"{text['stock_codes_with_multiple_nonblank_descriptions']:,} stock codes have multiple descriptions.",
            "Some variation may be spelling, packaging, or a genuine product change.",
        ),
        (
            "DQ-09", "Quantity", numeric["Quantity"]["iqr_outlier_count"], "Review",
            "Quantity is outside the full-data 1.5×IQR fences.",
            "Bulk orders and reversals can produce valid extreme values.",
            "Flag for investigation; do not trim or drop using IQR alone.",
            f"Fences are {numeric['Quantity']['iqr_lower_fence']:g} to {numeric['Quantity']['iqr_upper_fence']:g}.",
            "The distribution mixes positive sales and negative events, so IQR is a screening signal only.",
        ),
        (
            "DQ-10", "Price", numeric["Price"]["iqr_outlier_count"], "Review",
            "Price is outside the full-data 1.5×IQR fences.",
            "Fees, premium products, and adjustments can be legitimate extremes.",
            "Flag for investigation; do not cap or remove automatically.",
            f"Fences are {numeric['Price']['iqr_lower_fence']:g} to {numeric['Price']['iqr_upper_fence']:g}.",
            "IQR does not distinguish merchandise from administration.",
        ),
        (
            "DQ-11", "StockCode", business["nonstandard_stock_code_rows"], "Review",
            "Stock code fails a five-digit-plus-optional-letter pattern.",
            "Administrative codes and legitimate alternate product formats may need different analysis treatment.",
            "Review aggregated code frequencies and definitions before assigning product or fee classes.",
            f"{business['nonstandard_stock_code_count']:,} distinct codes meet this heuristic; examples are aggregated in the JSON profile.",
            "The pattern is a heuristic and also flags some valid product codes.",
        ),
        (
            "DQ-12", "Invoice / StockCode", business["rows_in_repeated_invoice_stock_pairs"], "Review",
            "An invoice and stock code combination appears on multiple rows.",
            "Line-level aggregation could double-count or incorrectly merge separate events.",
            "Retain separate rows until line semantics and timestamps are reviewed.",
            f"{business['repeated_invoice_stock_pairs']:,} distinct pairs repeat; this is broader than exact-row duplication.",
            "Repeated pairs can be legitimate transaction lines.",
        ),
        (
            "DQ-13", "Description", text["placeholder_rows_by_column"]["Description"], "Low",
            "Description matches a suspicious placeholder token.",
            "Product-name analysis may treat placeholders as real products.",
            "Review tokens before converting them to missing values in a derived field.",
            "The token list and matching rule are documented in the JSON profile.",
            "A short token can occasionally be a legitimate product label.",
        ),
    ]
    lines = [
        "# Data Quality Assessment — Online Retail II",
        "",
        ("This assessment uses `reports/quality/quality_profile.json`, generated from the unchanged CSV. "
        "Counts and percentages below are computed from that report. They are proposals for the next approved cleaning phase, not applied rules."),
        "",
        (f"**Denominator for every affected-record percentage:** {rows:,} transaction rows. "
        "A row may appear in several issues; issue counts must not be summed."),
        "**Severity:** High affects core metrics, Medium requires explicit treatment, Review is a screening signal, and Low has narrower impact.",
        "",
    ]
    for identifier, column, count, severity, description, impact, strategy, justification, uncertainty in issues:
        lines.extend(
            [
                f"## {identifier} — {description}",
                "",
                f"- **Affected column:** {column}",
                f"- **Affected records:** {count:,} ({100 * count / rows:.4f}% of all rows)",
                f"- **Severity:** {severity}",
                f"- **Potential business impact:** {impact}",
                f"- **Recommended strategy:** {strategy}",
                f"- **Justification:** {justification}",
                f"- **Remaining uncertainty:** {uncertainty}",
                "",
            ]
        )
    lines.extend(
        [
            "## Reconciled checks without a confirmed issue",
            "",
            (f"The profile found {profile['invoice_date']['invalid_nonblank_count']:,} invalid nonblank dates, "
            f"{profile['quantity']['invalid_nonblank_count']:,} invalid nonblank quantities, and "
            f"{profile['price']['invalid_nonblank_count']:,} invalid nonblank prices. "
            f"It found {business['invoices_with_multiple_nonblank_customers']:,} invoices with multiple nonblank customers "
            f"and {business['invoices_with_multiple_countries']:,} invoices with multiple countries."),
            "",
            ("The profile does not establish whether country names are semantically equivalent across languages, "
            "whether a repeated row is a duplicate business event, or whether a zero/negative price is valid. "
            "No destructive cleaning policy is finalized here."),
            "",
        ]
    )
    return "\n".join(lines)
