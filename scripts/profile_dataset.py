"""Run Phase 2 quality profiling without changing the raw dataset."""

import json
import logging
import os
import sys
import tempfile
from pathlib import Path

from datarefine.config import load_settings
from datarefine.currency import CURRENCY_NOTE
from datarefine.profiling import ProfileError
from datarefine.profiling_charts import generate_profiling_charts
from datarefine.profiling_extended import profile_dataset
from datarefine.quality_assessment import render_assessment
from datarefine.validation import InputValidationError


def _write_atomic(path: Path, content: str) -> None:
    """Replace one report only after it has been fully written."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _markdown(profile: dict[str, object]) -> str:
    """Render a compact report from computed aggregate metrics only."""

    blanks = profile["blank_cells_per_column"]
    distinct = profile["distinct_nonblank_values_per_column"]
    rows = profile["row_count"]
    lines = [
        "# Online Retail II Quality Profile",
        "",
        f"Source: `{profile['source_filename']}` (SHA-256 `{profile['source_sha256']}`).",
        f"Profiled at {profile['profiled_at_utc']}.",
        "",
        f"Rows: **{rows:,}**. Columns: **{profile['column_count']}**.",
        f"Rows with any blank field: **{profile['rows_with_any_blank']:,}**.",
        f"Rows with all fields blank: **{profile['rows_with_all_blank']:,}**.",
        f"Repeated rows after first occurrence: **{profile['duplicate_rows_after_first']:,}**.",
        "",
        "## Column summary",
        "",
        "| Column | Logical type | Blank fields | Blank % of rows | Distinct nonblank values |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for column in profile["column_names"]:
        lines.append(
            f"| `{column}` | {profile['logical_types'][column]} | "
            f"{blanks[column]:,} | {100 * blanks[column] / rows if rows else 0:.3f}% | {distinct[column]:,} |"
        )
    lines.extend(
        [
            "",
            "## Date and transaction signals",
            "",
            (f"Invoice date range: **{profile['invoice_date']['earliest']}** to "
            f"**{profile['invoice_date']['latest']}**."),
            f"Invalid nonblank dates: **{profile['invoice_date']['invalid_nonblank_count']:,}**.",
            f"Invoice rows with a C prefix: **{profile['invoice_c_prefix_rows']:,}**.",
            (f"Negative quantity rows: **{profile['quantity']['negative_count']:,}**; "
            f"zero quantity rows: **{profile['quantity']['zero_count']:,}**."),
            (f"Negative price rows: **{profile['price']['negative_count']:,}**; "
            f"zero price rows: **{profile['price']['zero_count']:,}**."),
            (f"Invalid nonblank quantity values: **{profile['quantity']['invalid_nonblank_count']:,}**; "
            f"invalid nonblank price values: **{profile['price']['invalid_nonblank_count']:,}**."),
            "",
            "## Interpretation",
            "",
            ("These are observed quality signals, not cleaning decisions. A C prefix is a cancellation proxy; "
            "negative quantity alone does not prove a return. Blank means an empty CSV field. "
            "Duplicates match all eight CSV fields exactly. The raw CSV was not modified. "
            "See `quality_profile.json` for all counts and definitions."),
            "",
        ]
    )
    if "extended" in profile:
        extended = profile["extended"]
        text = extended["text_quality"]
        business = extended["business_integrity"]
        dates = extended["date_analysis"]
        numbers = extended["numeric_descriptive"]
        lines.extend(
            [
                "## Structural and text quality",
                "",
                (f"Eight string columns use **{extended['in_memory_string_dataframe_bytes']:,} bytes** "
                "in summed Pandas deep memory across chunks, excluding index and processing overhead."),
                f"Rows with at least two blank fields: **{extended['rows_with_multiple_blank_fields']:,}**.",
                "",
                "| Text column | Outer whitespace rows | Repeated internal whitespace rows | Placeholder rows |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for column in text["leading_or_trailing_whitespace_rows_by_column"]:
            lines.append(
                f"| `{column}` | {text['leading_or_trailing_whitespace_rows_by_column'][column]:,} | "
                f"{text['repeated_internal_whitespace_rows_by_column'][column]:,} | "
                f"{text['placeholder_rows_by_column'][column]:,} |"
            )
        lines.extend(
            [
                "",
                (f"Stock codes with multiple nonblank descriptions: **{text['stock_codes_with_multiple_nonblank_descriptions']:,}**. "
                f"Blank description rows with a single observed description for their stock code: "
                f"**{text['blank_description_rows_with_single_observed_stock_description']:,}**; "
                "this is a candidate for review, not proof of the correct description."),
                f"Country spelling/case variant groups: **{text['country_name_variant_groups']:,}**.",
                "",
                "## Numerical description and IQR outliers",
                "",
                ("IQR fences are Q1 − 1.5 × IQR and Q3 + 1.5 × IQR, calculated across all valid values. "
                "Outliers are counted, not removed. Standard deviation uses the sample formula."),
                "",
                "| Column | Mean | Median | Std. dev. | Q1 | Q3 | 1st pct. | 99th pct. | Lower fence | Upper fence | Outliers |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for column in ("Quantity", "Price"):
            item = numbers[column]
            lines.append(
                f"| `{column}`{' (GBP, £)' if column == 'Price' else ''} | {item['mean']:.3f} | {item['median']:.3f} | "
                f"{item['standard_deviation_sample']:.3f} | {item['quartiles']['q1']:.3f} | "
                f"{item['quartiles']['q3']:.3f} | {item['percentiles']['1']:.3f} | "
                f"{item['percentiles']['99']:.3f} | {item['iqr_lower_fence']:.3f} | "
                f"{item['iqr_upper_fence']:.3f} | {item['iqr_outlier_count']:,} |"
            )
        lines.extend(
            [
                "",
                "## Date and business integrity",
                "",
                (f"Observed ISO date-time fields: **{dates['observed_format_counts']['iso_datetime']:,}**; "
                f"date-only fields: **{dates['observed_format_counts']['iso_date']:,}**; "
                f"other nonblank formats: **{dates['observed_format_counts']['other_nonblank']:,}**."),
                "Monthly, weekday, and hourly row counts are in the JSON report.",
                (f"Unique invoices: **{business['unique_invoices']:,}**; stock codes: "
                f"**{business['unique_stock_codes']:,}**; identifiable customers: "
                f"**{business['unique_identifiable_customers']:,}**; countries: "
                f"**{business['unique_countries']:,}**."),
                (f"Invoices with multiple nonblank customers: "
                f"**{business['invoices_with_multiple_nonblank_customers']:,}**; "
                f"multiple countries: **{business['invoices_with_multiple_countries']:,}**."),
                (f"Repeated invoice/stock-code combinations: **{business['repeated_invoice_stock_pairs']:,}** "
                f"pairs covering **{business['rows_in_repeated_invoice_stock_pairs']:,}** rows."),
                (f"Rows with nonstandard stock codes: **{business['nonstandard_stock_code_rows']:,}** "
                "under the documented five-digit-code heuristic; these are not automatically invalid."),
                (f"C-prefix rows with negative quantity: "
                f"**{business['cancellation_negative_quantity_overlap']['c_prefix_and_negative_quantity']:,}**."),
                "Price sign intersections and top aggregate country/code counts are in the JSON report.",
                "",
            ]
        )
    lines.extend(["", CURRENCY_NOTE, ""])
    return "\n".join(lines)


def main() -> int:
    """Validate the source, profile it, and publish aggregate reports."""

    settings = load_settings()
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=settings.logs_dir / "profiling.log",
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        force=True,
    )
    logger = logging.getLogger(__name__)
    metadata_path = settings.reports_dir / "quality" / "dataset_metadata.json"
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        csv_path = settings.raw_dir / metadata["generated_csv_filename"]
        profile = profile_dataset(
            settings,
            csv_path,
            expected_sha256=metadata["generated_csv_sha256"],
            expected_rows=metadata["combined_record_count"],
        )
        report_dir = settings.reports_dir / "quality"
        _write_atomic(
            report_dir / "quality_profile.json",
            json.dumps(profile, indent=2, ensure_ascii=False) + "\n",
        )
        _write_atomic(report_dir / "quality_profile.md", _markdown(profile))
        _write_atomic(
            settings.project_root / "docs" / "DATA_QUALITY_ASSESSMENT.md",
            render_assessment(profile),
        )
        charts = generate_profiling_charts(
            profile, settings.reports_dir / "charts" / "profiling"
        )
    except (InputValidationError, ProfileError, OSError, KeyError, ValueError) as exc:
        logger.error("Profiling failed: type=%s", type(exc).__name__)
        print("DataRefine error: profiling input or report is invalid", file=sys.stderr)
        return 1
    logger.info("Profiling completed: rows=%d", profile["row_count"])
    print(f"Profiled {profile['row_count']} rows; generated {len(charts)} charts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
