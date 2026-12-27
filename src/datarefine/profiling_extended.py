"""Additional aggregate quality measures for the retail transaction CSV."""

import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

from datarefine.acquisition import sha256_file
from datarefine.config import Settings
from datarefine.profiling import CHUNK_ROWS, ProfileError, profile_csv
from datarefine.validation import EXPECTED_COLUMNS

TEXT_COLUMNS = ("Invoice", "StockCode", "Description", "Customer ID", "Country")
PLACEHOLDERS = frozenset({"?", "-", "na", "n/a", "none", "null", "unknown", "missing", "tbd"})
STANDARD_STOCK_PATTERN = re.compile(r"\d{5}[A-Za-z]?")
DATE_TIME_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?")
DATE_ONLY_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


def _numeric_summary(values: np.ndarray) -> dict[str, object]:
    """Describe all finite values, outliers, and sign groups."""

    if values.size == 0:
        return {"valid_count": 0}
    percentiles = np.percentile(values, [1, 5, 25, 50, 75, 95, 99])
    q1, median, q3 = percentiles[2], percentiles[3], percentiles[4]
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    inliers = values[(values >= lower) & (values <= upper)]
    transformed = np.sign(values) * np.log1p(np.abs(values))
    histogram, edges = np.histogram(transformed, bins=80)

    def sign_summary(group: np.ndarray) -> dict[str, float | int | None]:
        if group.size == 0:
            return {"count": 0, "median": None, "mean": None, "minimum": None, "maximum": None}
        return {
            "count": int(group.size),
            "median": float(np.median(group)),
            "mean": float(np.mean(group)),
            "minimum": float(np.min(group)),
            "maximum": float(np.max(group)),
        }

    return {
        "valid_count": int(values.size),
        "minimum": float(np.min(values)),
        "maximum": float(np.max(values)),
        "mean": float(np.mean(values)),
        "median": float(median),
        "standard_deviation_sample": float(np.std(values, ddof=1)) if values.size > 1 else None,
        "quartiles": {"q1": float(q1), "q2": float(median), "q3": float(q3)},
        "percentiles": {str(p): float(v) for p, v in zip((1, 5, 25, 50, 75, 95, 99), percentiles)},
        "iqr": float(iqr),
        "iqr_lower_fence": float(lower),
        "iqr_upper_fence": float(upper),
        "iqr_outlier_count": int(((values < lower) | (values > upper)).sum()),
        "lower_whisker": float(np.min(inliers)) if inliers.size else None,
        "upper_whisker": float(np.max(inliers)) if inliers.size else None,
        "positive": sign_summary(values[values > 0]),
        "negative": sign_summary(values[values < 0]),
        "zero_count": int((values == 0).sum()),
        "signed_log1p_histogram": {
            "counts": histogram.astype(int).tolist(),
            "edges": edges.tolist(),
            "axis_definition": "sign(value) * ln(1 + abs(value)); all valid values included",
        },
    }


def _add_counter(target: Counter[str], source: pd.Series) -> None:
    """Add a value-count Series to a string-keyed counter."""

    target.update({str(key): int(value) for key, value in source.items()})


def _extended_metrics(settings: Settings, csv_path: Path) -> dict[str, object]:
    """Compute the missing Phase 2 measures in bounded CSV chunks."""

    memory_bytes = 0
    multiple_blank_rows = 0
    leading_trailing = Counter({column: 0 for column in TEXT_COLUMNS})
    repeated_whitespace = Counter({column: 0 for column in TEXT_COLUMNS})
    placeholder_counts = Counter({column: 0 for column in TEXT_COLUMNS})
    case_variants: dict[str, dict[str, set[str]]] = {
        "Description": defaultdict(set),
        "Country": defaultdict(set),
    }
    capitalization_variants: dict[str, dict[str, set[str]]] = {
        "Description": defaultdict(set),
        "Country": defaultdict(set),
    }
    stock_descriptions: dict[str, set[str]] = defaultdict(set)
    missing_description_stock = Counter()
    stock_counts = Counter()
    country_counts = Counter()
    nonstandard_codes = Counter()
    invoice_customers: dict[str, set[str]] = defaultdict(set)
    invoice_countries: dict[str, set[str]] = defaultdict(set)
    invoices_with_blank_customer = set()
    invoice_counts = Counter()
    formats = Counter({"iso_datetime": 0, "iso_date": 0, "other_nonblank": 0, "blank": 0})
    monthly, weekday, hourly = Counter(), Counter(), Counter()
    numeric_values: dict[str, list[np.ndarray]] = {"Quantity": [], "Price": []}
    overlap = Counter()
    price_characteristics = {
        "zero": Counter(),
        "negative": Counter(),
    }
    row_count = 0

    with tempfile.TemporaryDirectory(prefix=".profile-pairs-", dir=settings.raw_dir) as temp:  # noqa: SIM117 - close SQLite before deleting its directory
        with closing(sqlite3.connect(Path(temp) / "pairs.sqlite3")) as connection:
            connection.execute(
                "CREATE TABLE pair_counts (invoice TEXT, stock TEXT, n INTEGER NOT NULL, "
                "PRIMARY KEY (invoice, stock)) WITHOUT ROWID"
            )
            for frame in pd.read_csv(
                csv_path,
                dtype=str,
                keep_default_na=False,
                na_filter=False,
                chunksize=CHUNK_ROWS,
                encoding="utf-8",
            ):
                if tuple(frame.columns) != EXPECTED_COLUMNS:
                    raise ProfileError("CSV schema changed during extended profiling")
                row_count += len(frame)
                memory_bytes += int(frame.memory_usage(index=False, deep=True).sum())
                blanks = frame.eq("")
                multiple_blank_rows += int((blanks.sum(axis=1) >= 2).sum())

                for column in TEXT_COLUMNS:
                    values = frame[column]
                    present = values.ne("")
                    leading_trailing[column] += int((present & values.ne(values.str.strip())).sum())
                    repeated_whitespace[column] += int(values.str.contains(r"\S\s{2,}\S", regex=True).sum())
                    placeholder_counts[column] += int(
                        values.str.strip().str.casefold().isin(PLACEHOLDERS).sum()
                    )
                for column in ("Description", "Country"):
                    for original in frame.loc[frame[column].ne(""), column].unique():
                        case_variants[column][original.strip().casefold()].add(original)
                        capitalization_variants[column][original.casefold()].add(original)

                _add_counter(stock_counts, frame["StockCode"].value_counts())
                _add_counter(country_counts, frame["Country"].value_counts())
                _add_counter(invoice_counts, frame["Invoice"].value_counts())
                missing_description_stock.update(
                    frame.loc[blanks["Description"], "StockCode"].tolist()
                )
                for stock, description in frame.loc[
                    ~blanks["Description"], ["StockCode", "Description"]
                ].drop_duplicates().itertuples(index=False, name=None):
                    stock_descriptions[stock].add(description)

                for code, count in frame["StockCode"].value_counts().items():
                    if not STANDARD_STOCK_PATTERN.fullmatch(code):
                        nonstandard_codes[code] += int(count)

                for invoice, customer, country in frame[
                    ["Invoice", "Customer ID", "Country"]
                ].drop_duplicates().itertuples(index=False, name=None):
                    if customer:
                        invoice_customers[invoice].add(customer)
                    else:
                        invoices_with_blank_customer.add(invoice)
                    if country:
                        invoice_countries[invoice].add(country)

                connection.executemany(
                    "INSERT INTO pair_counts VALUES (?, ?, 1) "
                    "ON CONFLICT(invoice, stock) DO UPDATE SET n = n + 1",
                    frame[["Invoice", "StockCode"]].itertuples(index=False, name=None),
                )

                for column in ("Quantity", "Price"):
                    parsed = pd.to_numeric(frame[column], errors="coerce")
                    values = parsed[parsed.notna() & np.isfinite(parsed)].to_numpy(dtype=float)
                    numeric_values[column].append(values)

                dates = frame["InvoiceDate"]
                formats["blank"] += int(dates.eq("").sum())
                formats["iso_datetime"] += int(dates.str.fullmatch(DATE_TIME_PATTERN).sum())
                formats["iso_date"] += int(dates.str.fullmatch(DATE_ONLY_PATTERN).sum())
                formats["other_nonblank"] += int(
                    (dates.ne("") & ~dates.str.fullmatch(DATE_TIME_PATTERN) & ~dates.str.fullmatch(DATE_ONLY_PATTERN)).sum()
                )
                parsed_dates = pd.to_datetime(
                    dates.where(dates.ne("")), errors="coerce", format="ISO8601"
                ).dropna()
                _add_counter(monthly, parsed_dates.dt.to_period("M").astype(str).value_counts())
                _add_counter(weekday, parsed_dates.dt.day_name().value_counts())
                _add_counter(hourly, parsed_dates.dt.hour.astype(str).value_counts())

                cancelled = frame["Invoice"].str.upper().str.startswith("C")
                quantities = pd.to_numeric(frame["Quantity"], errors="coerce")
                prices = pd.to_numeric(frame["Price"], errors="coerce")
                negative_quantity = quantities.lt(0)
                overlap["c_prefix_and_negative_quantity"] += int((cancelled & negative_quantity).sum())
                overlap["c_prefix_without_negative_quantity"] += int((cancelled & ~negative_quantity).sum())
                overlap["negative_quantity_without_c_prefix"] += int((~cancelled & negative_quantity).sum())
                for label, mask in (("zero", prices.eq(0)), ("negative", prices.lt(0))):
                    chars = price_characteristics[label]
                    chars["row_count"] += int(mask.sum())
                    chars["c_prefix_rows"] += int((mask & cancelled).sum())
                    chars["negative_quantity_rows"] += int((mask & negative_quantity).sum())
                    chars["blank_description_rows"] += int((mask & blanks["Description"]).sum())
                    chars["blank_customer_id_rows"] += int((mask & blanks["Customer ID"]).sum())

            connection.commit()
            pair_stats = connection.execute(
                "SELECT COUNT(*), COALESCE(SUM(n - 1), 0), COALESCE(SUM(n), 0) "
                "FROM pair_counts WHERE n > 1"
            ).fetchone()

    recovered_description_rows = sum(
        count for stock, count in missing_description_stock.items()
        if len(stock_descriptions[stock]) == 1
    )
    multi_description_codes = {
        stock for stock, descriptions in stock_descriptions.items()
        if len(descriptions) > 1
    }
    multi_customer_invoices = {
        invoice for invoice, customers in invoice_customers.items()
        if len(customers) > 1
    }
    multi_country_invoices = {
        invoice for invoice, countries in invoice_countries.items()
        if len(countries) > 1
    }
    numeric = {
        column: _numeric_summary(np.concatenate(chunks))
        for column, chunks in numeric_values.items()
    }
    return {
        "row_count_check": row_count,
        "in_memory_string_dataframe_bytes": memory_bytes,
        "in_memory_definition": "Sum of Pandas deep memory usage for eight string columns across all chunks; excludes index and processing overhead",
        "rows_with_multiple_blank_fields": multiple_blank_rows,
        "text_quality": {
            "leading_or_trailing_whitespace_rows_by_column": dict(leading_trailing),
            "repeated_internal_whitespace_rows_by_column": dict(repeated_whitespace),
            "placeholder_rows_by_column": dict(placeholder_counts),
            "case_or_spacing_variant_groups": {
                column: sum(len(variants) > 1 for variants in groups.values())
                for column, groups in case_variants.items()
            },
            "capitalization_variant_groups": {
                column: sum(len(variants) > 1 for variants in groups.values())
                for column, groups in capitalization_variants.items()
            },
            "stock_codes_with_multiple_nonblank_descriptions": len(multi_description_codes),
            "rows_with_stock_code_having_multiple_descriptions": sum(
                stock_counts[stock] for stock in multi_description_codes
            ),
            "blank_description_rows_with_single_observed_stock_description": recovered_description_rows,
            "blank_description_rows_without_single_observed_stock_description": sum(missing_description_stock.values()) - recovered_description_rows,
            "country_name_variant_groups": sum(
                len(variants) > 1 for variants in case_variants["Country"].values()
            ),
            "definitions": {
                "placeholder": "Case-insensitive exact match after trimming to ?, -, na, n/a, none, null, unknown, missing, or tbd",
                "case_variant": "More than one original spelling for the same stripped, casefolded text",
                "capitalization_variant": "More than one original spelling for the same casefolded text without trimming",
                "stock_description": "Distinct nonblank descriptions observed for one exact stock code",
            },
        },
        "numeric_descriptive": numeric,
        "date_analysis": {
            "observed_format_counts": dict(formats),
            "monthly_row_counts": dict(sorted(monthly.items())),
            "day_of_week_row_counts": {
                day: weekday[day]
                for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
            },
            "hourly_row_counts": {str(hour): hourly[str(hour)] for hour in range(24)},
            "definitions": {
                "monthly": "Transaction rows grouped by parsed invoice calendar month",
                "day_of_week": "Transaction rows grouped by parsed invoice weekday",
                "hourly": "Transaction rows grouped by parsed invoice hour; source timezone unspecified",
            },
        },
        "business_integrity": {
            "unique_invoices": len(invoice_counts),
            "unique_stock_codes": len(stock_counts),
            "unique_identifiable_customers": len({
                customer for customers in invoice_customers.values() for customer in customers
            }),
            "unique_countries": len(country_counts),
            "invoices_with_multiple_nonblank_customers": len(multi_customer_invoices),
            "rows_in_invoices_with_multiple_nonblank_customers": sum(
                invoice_counts[invoice] for invoice in multi_customer_invoices
            ),
            "invoices_with_multiple_countries": len(multi_country_invoices),
            "rows_in_invoices_with_multiple_countries": sum(
                invoice_counts[invoice] for invoice in multi_country_invoices
            ),
            "invoices_with_blank_and_nonblank_customer": len(
                invoices_with_blank_customer & invoice_customers.keys()
            ),
            "repeated_invoice_stock_pairs": int(pair_stats[0]),
            "extra_rows_in_repeated_invoice_stock_pairs": int(pair_stats[1]),
            "rows_in_repeated_invoice_stock_pairs": int(pair_stats[2]),
            "nonstandard_stock_code_rows": sum(nonstandard_codes.values()),
            "nonstandard_stock_code_count": len(nonstandard_codes),
            "top_nonstandard_stock_codes": [
                {"stock_code": code, "rows": count}
                for code, count in nonstandard_codes.most_common(10)
            ],
            "cancellation_negative_quantity_overlap": dict(overlap),
            "zero_price_characteristics": dict(price_characteristics["zero"]),
            "negative_price_characteristics": dict(price_characteristics["negative"]),
            "top_countries_by_row_count": [
                {"country": country, "rows": count}
                for country, count in country_counts.most_common(10)
            ],
            "definitions": {
                "invoice": "Exact nonblank Invoice text; rows are transaction lines, not distinct purchases",
                "repeated_pair": "Same exact Invoice and StockCode combination on more than one row",
                "nonstandard_stock": "StockCode does not match five digits with an optional letter suffix; heuristic only",
                "multiple_customers": "One Invoice has more than one distinct nonblank Customer ID",
            },
        },
    }


def profile_dataset(
    settings: Settings,
    csv_path: Path,
    expected_sha256: str | None = None,
    expected_rows: int | None = None,
) -> dict[str, object]:
    """Reuse the existing baseline profiler and append extended measures."""

    result = profile_csv(settings, csv_path, expected_sha256, expected_rows)
    result["extended"] = _extended_metrics(settings, csv_path)
    result["extended"]["observed_csv_read_dtypes"] = {
        column: "string" for column in EXPECTED_COLUMNS
    }
    result["extended"]["blank_percent_of_rows_per_column"] = {
        column: 100 * count / result["row_count"] if result["row_count"] else 0.0
        for column, count in result["blank_cells_per_column"].items()
    }
    if result["extended"]["row_count_check"] != result["row_count"]:
        raise ProfileError("Extended profile row count does not reconcile")
    if sha256_file(csv_path) != result["source_sha256"]:
        raise ProfileError("CSV changed during extended profiling")
    return result
