"""Chunked, privacy-safe quality profiling of the unmodified retail CSV."""

import json
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from datarefine.acquisition import sha256_file
from datarefine.config import Settings
from datarefine.validation import EXPECTED_COLUMNS, validate_csv_file

CHUNK_ROWS = 50_000
LOGICAL_TYPES = {
    "Invoice": "identifier text",
    "StockCode": "identifier text",
    "Description": "text",
    "Quantity": "whole number",
    "InvoiceDate": "date and time",
    "Price": "number",
    "Customer ID": "identifier text",
    "Country": "text",
}


class ProfileError(ValueError):
    """A profile failure that can be shown without revealing row values."""


def _numeric_metrics(series: pd.Series) -> dict[str, int | float | None]:
    """Count numeric validity and signs without altering source values."""

    present = series.ne("")
    parsed = pd.to_numeric(series.where(present), errors="coerce")
    finite = parsed.notna() & np.isfinite(parsed)
    valid = present & finite
    values = parsed[valid]
    return {
        "valid_count": int(valid.sum()),
        "invalid_nonblank_count": int((present & ~finite).sum()),
        "negative_count": int((values < 0).sum()),
        "zero_count": int((values == 0).sum()),
        "positive_count": int((values > 0).sum()),
        "fractional_count": int(((values % 1) != 0).sum()),
        "minimum": float(values.min()) if not values.empty else None,
        "maximum": float(values.max()) if not values.empty else None,
    }


def _merge_numeric(
    total: dict[str, int | float | None], chunk: dict[str, int | float | None]
) -> None:
    """Accumulate numeric counters and extrema from one chunk."""

    for key in (
        "valid_count",
        "invalid_nonblank_count",
        "negative_count",
        "zero_count",
        "positive_count",
        "fractional_count",
    ):
        total[key] += chunk[key]
    for key, compare in (("minimum", min), ("maximum", max)):
        value = chunk[key]
        if value is not None:
            total[key] = value if total[key] is None else compare(total[key], value)


def _new_numeric_metrics() -> dict[str, int | float | None]:
    """Create neutral counters for one numeric column."""

    return {
        "valid_count": 0,
        "invalid_nonblank_count": 0,
        "negative_count": 0,
        "zero_count": 0,
        "positive_count": 0,
        "fractional_count": 0,
        "minimum": None,
        "maximum": None,
    }


def profile_csv(
    settings: Settings,
    csv_path: Path,
    expected_sha256: str | None = None,
    expected_rows: int | None = None,
) -> dict[str, object]:
    """Compute aggregate quality measures from the raw CSV in bounded chunks."""

    validated_rows = validate_csv_file(
        csv_path, settings.raw_dir, settings.max_input_file_size_bytes
    )
    actual_hash = sha256_file(csv_path)
    if expected_sha256 is not None and actual_hash != expected_sha256:
        raise ProfileError("CSV checksum differs from acquisition metadata")
    if expected_rows is not None and validated_rows != expected_rows:
        raise ProfileError("CSV row count differs from acquisition metadata")

    missing = dict.fromkeys(EXPECTED_COLUMNS, 0)
    distinct: dict[str, set[str]] = {column: set() for column in EXPECTED_COLUMNS}
    quantity = _new_numeric_metrics()
    price = _new_numeric_metrics()
    rows = 0
    rows_with_any_blank = 0
    rows_with_all_blank = 0
    duplicate_rows = 0
    cancellation_prefix_rows = 0
    invalid_dates = 0
    earliest: pd.Timestamp | None = None
    latest: pd.Timestamp | None = None

    # The temporary index stays under Git-ignored raw data and is deleted on exit.
    with tempfile.TemporaryDirectory(prefix=".profile-", dir=settings.raw_dir) as temp:  # noqa: SIM117 - close SQLite before deleting its directory
        with closing(sqlite3.connect(Path(temp) / "duplicates.sqlite3")) as connection:
            connection.execute(
                "CREATE TABLE seen (row_text TEXT PRIMARY KEY) WITHOUT ROWID"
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
                    raise ProfileError("CSV schema changed during profiling")
                chunk_rows = len(frame)
                rows += chunk_rows
                blanks = frame.eq("")
                rows_with_any_blank += int(blanks.any(axis=1).sum())
                rows_with_all_blank += int(blanks.all(axis=1).sum())
                for column in EXPECTED_COLUMNS:
                    missing[column] += int(blanks[column].sum())
                    distinct[column].update(frame.loc[~blanks[column], column].unique())

                _merge_numeric(quantity, _numeric_metrics(frame["Quantity"]))
                _merge_numeric(price, _numeric_metrics(frame["Price"]))
                cancellation_prefix_rows += int(
                    frame["Invoice"].str.upper().str.startswith("C").sum()
                )

                date_text = frame["InvoiceDate"]
                present_date = date_text.ne("")
                parsed_dates = pd.to_datetime(
                    date_text.where(present_date), errors="coerce", format="ISO8601"
                )
                invalid_dates += int((present_date & parsed_dates.isna()).sum())
                valid_dates = parsed_dates.dropna()
                if not valid_dates.empty:
                    chunk_min = valid_dates.min()
                    chunk_max = valid_dates.max()
                    earliest = chunk_min if earliest is None else min(earliest, chunk_min)
                    latest = chunk_max if latest is None else max(latest, chunk_max)

                serialized_rows = (
                    (
                        json.dumps(row, ensure_ascii=False, separators=(",", ":")),
                    )
                    for row in frame.itertuples(index=False, name=None)
                )
                before = connection.total_changes
                connection.executemany(
                    "INSERT OR IGNORE INTO seen VALUES (?)", serialized_rows
                )
                duplicate_rows += chunk_rows - (connection.total_changes - before)
            connection.commit()

    if rows != validated_rows:
        raise ProfileError("Profile row count does not match validated CSV")

    return {
        "source_filename": csv_path.name,
        "source_sha256": actual_hash,
        "profiled_at_utc": datetime.now(UTC).isoformat(),
        "row_count": rows,
        "column_count": len(EXPECTED_COLUMNS),
        "column_names": list(EXPECTED_COLUMNS),
        "logical_types": LOGICAL_TYPES,
        "blank_cells_per_column": missing,
        "distinct_nonblank_values_per_column": {
            column: len(values) for column, values in distinct.items()
        },
        "rows_with_any_blank": rows_with_any_blank,
        "rows_with_all_blank": rows_with_all_blank,
        "duplicate_rows_after_first": duplicate_rows,
        "duplicate_method": "Exact match across all eight serialized CSV fields",
        "invoice_c_prefix_rows": cancellation_prefix_rows,
        "quantity": quantity,
        "price": price,
        "invoice_date": {
            "valid_count": rows - missing["InvoiceDate"] - invalid_dates,
            "invalid_nonblank_count": invalid_dates,
            "earliest": earliest.isoformat() if earliest is not None else None,
            "latest": latest.isoformat() if latest is not None else None,
        },
        "definitions": {
            "blank": "An empty CSV field; whitespace and literal NA are not counted as blank",
            "duplicate": "A repeated row across all eight serialized CSV fields, after its first occurrence",
            "c_prefix": "Invoice text begins with C, ignoring case; a proxy for cancellation rows",
            "numeric": "A nonblank field parseable as a finite number",
        },
    }
