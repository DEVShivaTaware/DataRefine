"""Input boundary checks for workbook and CSV files."""

import csv
import os
import zipfile
from pathlib import Path

EXPECTED_COLUMNS = (
    "Invoice",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "Price",
    "Customer ID",
    "Country",
)


class InputValidationError(ValueError):
    """A validation failure with a safe, non-record-specific message."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


def validate_input_file(
    path: Path,
    raw_dir: Path,
    allowed_suffixes: tuple[str, ...],
    max_size_bytes: int,
) -> Path:
    """Resolve and bound a nonempty input file within the raw directory."""

    if ".." in path.parts:
        raise InputValidationError("path", "Parent-directory traversal is not allowed")
    if os.name == "nt" and path.drive and path.drive.casefold() != raw_dir.drive.casefold():
        raise InputValidationError("path", "Input file is outside the raw directory")
    if path.suffix.lower() not in allowed_suffixes:
        raise InputValidationError("extension", "Unsupported input file extension")
    for component in (path, *path.parents):
        if component == raw_dir.parent:
            break
        if component.is_symlink() or (hasattr(component, "is_junction") and component.is_junction()):
            raise InputValidationError("path", "Input links and junctions are not allowed")
    approved_dir = raw_dir.resolve()
    resolved = path.resolve(strict=False)
    if not resolved.is_relative_to(approved_dir):
        raise InputValidationError("path", "Input file is outside the raw directory")
    if not resolved.is_file():
        raise InputValidationError("missing", "Input file does not exist")
    size = resolved.stat().st_size
    if size == 0:
        raise InputValidationError("empty", "Input file is empty")
    if size > max_size_bytes:
        raise InputValidationError("oversize", "Input file exceeds the size limit")
    return resolved


def validate_columns(columns: tuple[object, ...]) -> None:
    """Require the original eight headers in their observed order."""

    if not all(isinstance(name, str) for name in columns):
        raise InputValidationError("columns", "Input columns are invalid")
    if len(set(columns)) != len(columns):
        raise InputValidationError("duplicate_columns", "Duplicate column names found")
    if columns != EXPECTED_COLUMNS:
        raise InputValidationError("columns", "Input columns do not match the schema")


def validate_workbook_file(path: Path, raw_dir: Path, max_size_bytes: int) -> Path:
    """Validate the workbook path, size, and XLSX container signature."""

    resolved = validate_input_file(path, raw_dir, (".xlsx",), max_size_bytes)
    if not zipfile.is_zipfile(resolved):
        raise InputValidationError("workbook", "Workbook format is invalid")
    return resolved


def validate_csv_file(path: Path, raw_dir: Path, max_size_bytes: int) -> int:
    """Validate UTF-8 CSV structure and return its data-row count."""

    resolved = validate_input_file(path, raw_dir, (".csv",), max_size_bytes)
    try:
        with resolved.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, strict=True)
            try:
                header = tuple(next(reader))
            except StopIteration as exc:
                raise InputValidationError("empty", "CSV file is empty") from exc
            validate_columns(header)
            count = 0
            for row in reader:
                if len(row) != len(EXPECTED_COLUMNS):
                    raise InputValidationError("csv", "CSV row width is invalid")
                count += 1
    except (UnicodeError, csv.Error) as exc:
        raise InputValidationError("csv", "CSV encoding or structure is invalid") from exc
    return count
