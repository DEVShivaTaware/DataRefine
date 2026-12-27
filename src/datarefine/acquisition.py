"""Preserving acquisition and workbook-to-CSV conversion."""

import hashlib
import json
import logging
import os
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime
from datetime import time as clock_time
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from datarefine.config import Settings
from datarefine.validation import (
    EXPECTED_COLUMNS,
    InputValidationError,
    validate_columns,
    validate_csv_file,
    validate_workbook_file,
)

SOURCE_URL = "https://archive.ics.uci.edu/dataset/502/online+retail+ii"
DOWNLOAD_URL = "https://archive.ics.uci.edu/static/public/502/online%2Bretail%2Bii.zip"
LICENSE = "CC BY 4.0"
DATASET_NAME = "UCI Online Retail II"
WORKBOOK_NAME = "online_retail_II.xlsx"
CSV_NAME = "online_retail_ii.csv"
CHUNK_ROWS = 10_000
LOGGER = logging.getLogger(__name__)


class AcquisitionError(RuntimeError):
    """An acquisition failure with a privacy-safe error code."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class ConversionResult:
    """Observed conversion counts and file fingerprints."""

    workbook: Path
    workbook_size: int
    workbook_sha256: str
    csv_path: Path
    csv_size: int
    csv_sha256: str
    worksheet_counts: dict[str, int]
    combined_count: int
    duration_seconds: float
    acquisition_method: str
    acquisition_timestamp: str


def sha256_file(path: Path) -> str:
    """Hash a file without loading it into memory."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _copy_bounded(source: object, target: object, max_size_bytes: int) -> None:
    """Copy a stream, rejecting an oversized result."""

    copied = 0
    while block := source.read(1024 * 1024):
        copied += len(block)
        if copied > max_size_bytes:
            raise InputValidationError("oversize", "Input file exceeds the size limit")
        target.write(block)


def acquire_workbook(settings: Settings) -> tuple[Path, str]:
    """Reuse the original workbook or retrieve it from UCI's ZIP archive."""

    workbook = settings.raw_dir / WORKBOOK_NAME
    if workbook.exists() or workbook.is_symlink():
        return (
            validate_workbook_file(
                workbook, settings.raw_dir, settings.max_input_file_size_bytes
            ),
            "existing_local_file",
        )

    settings.raw_dir.mkdir(parents=True, exist_ok=True)
    archive_path: Path | None = None
    workbook_temp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=settings.raw_dir, prefix=".download-", suffix=".zip", delete=False
        ) as archive_file:
            archive_path = Path(archive_file.name)
            with urllib.request.urlopen(DOWNLOAD_URL, timeout=60) as response:
                _copy_bounded(
                    response, archive_file, settings.max_input_file_size_bytes
                )
        with zipfile.ZipFile(archive_path) as archive:
            members = [
                member
                for member in archive.infolist()
                if member.filename == WORKBOOK_NAME and not member.is_dir()
            ]
            if len(members) != 1:
                raise AcquisitionError("archive", "Official archive has no expected workbook")
            if members[0].file_size > settings.max_input_file_size_bytes:
                raise InputValidationError("oversize", "Input file exceeds the size limit")
            with tempfile.NamedTemporaryFile(
                dir=settings.raw_dir, prefix=".workbook-", suffix=".xlsx", delete=False
            ) as workbook_file:
                workbook_temp = Path(workbook_file.name)
                with archive.open(members[0]) as source:
                    _copy_bounded(
                        source, workbook_file, settings.max_input_file_size_bytes
                    )
        validate_workbook_file(
            workbook_temp, settings.raw_dir, settings.max_input_file_size_bytes
        )
        os.replace(workbook_temp, workbook)
        workbook_temp = None
        LOGGER.info("Official workbook acquired")
        return workbook, "downloaded_from_uci"
    except (OSError, urllib.error.URLError, zipfile.BadZipFile) as exc:
        raise AcquisitionError(
            "download", "Official dataset download or extraction failed"
        ) from exc
    finally:
        if archive_path is not None:
            archive_path.unlink(missing_ok=True)
        if workbook_temp is not None:
            workbook_temp.unlink(missing_ok=True)


def _identifier_text(value: object) -> object:
    """Represent stored Excel identifiers as text without losing letters or zeros."""

    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _csv_value(value: object, column: str) -> object:
    """Convert only serialization-specific types, without cleaning records."""

    if column in {"Invoice", "StockCode", "Customer ID"}:
        return _identifier_text(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (date, clock_time)):
        return value.isoformat()
    return value


def _write_chunk(rows: list[list[object]], handle: object, header: bool) -> None:
    """Write a bounded DataFrame while retaining source row order."""

    frame = pd.DataFrame(rows, columns=EXPECTED_COLUMNS, dtype=object)
    frame.to_csv(handle, index=False, header=header, lineterminator="\n")


def convert_workbook(
    settings: Settings,
    workbook_path: Path,
    acquisition_method: str = "existing_local_file",
) -> ConversionResult:
    """Validate and stream all transaction sheets into one UTF-8 CSV."""

    started = time.perf_counter()
    acquisition_timestamp = datetime.now(UTC).isoformat()
    workbook_path = validate_workbook_file(
        workbook_path, settings.raw_dir, settings.max_input_file_size_bytes
    )
    workbook_size = workbook_path.stat().st_size
    original_hash = sha256_file(workbook_path)
    csv_path = settings.raw_dir / CSV_NAME
    csv_temp: Path | None = None
    book = None
    counts: dict[str, int] = {}
    try:
        book = load_workbook(workbook_path, read_only=True, data_only=False)
        if not book.sheetnames:
            raise InputValidationError("workbook", "Workbook has no worksheets")
        for sheet in book:
            header_rows = sheet.iter_rows(min_row=1, max_row=1, values_only=True)
            try:
                header = tuple(next(header_rows))
            except StopIteration as exc:
                raise InputValidationError(
                    "columns", "Worksheet has no header"
                ) from exc
            validate_columns(header)

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=settings.raw_dir,
            prefix=".conversion-",
            suffix=".csv",
            delete=False,
        ) as csv_file:
            csv_temp = Path(csv_file.name)
            write_header = True
            for sheet in book:
                count = 0
                rows: list[list[object]] = []
                for excel_row in sheet.iter_rows(min_row=2):
                    if any(cell.data_type == "f" for cell in excel_row):
                        raise InputValidationError(
                            "formula", "Workbook contains an unsupported formula"
                        )
                    rows.append(
                        [
                            _csv_value(cell.value, column)
                            for cell, column in zip(excel_row, EXPECTED_COLUMNS)
                        ]
                    )
                    count += 1
                    if len(rows) == CHUNK_ROWS:
                        _write_chunk(rows, csv_file, write_header)
                        write_header = False
                        rows.clear()
                if rows:
                    _write_chunk(rows, csv_file, write_header)
                    write_header = False
                counts[sheet.title] = count
                LOGGER.info("Worksheet converted: rows=%d", count)
            if write_header:
                _write_chunk([], csv_file, True)

        combined_count = sum(counts.values())
        csv_count = validate_csv_file(
            csv_temp, settings.raw_dir, settings.max_input_file_size_bytes
        )
        if csv_count != combined_count:
            raise AcquisitionError("count", "Converted row count does not reconcile")
        if sha256_file(workbook_path) != original_hash:
            raise AcquisitionError("source_changed", "Original workbook changed")
        csv_size = csv_temp.stat().st_size
        csv_hash = sha256_file(csv_temp)
        os.replace(csv_temp, csv_path)
        csv_temp = None
        LOGGER.info("Conversion completed: rows=%d", combined_count)
        return ConversionResult(
            workbook=workbook_path,
            workbook_size=workbook_size,
            workbook_sha256=original_hash,
            csv_path=csv_path,
            csv_size=csv_size,
            csv_sha256=csv_hash,
            worksheet_counts=counts,
            combined_count=combined_count,
            duration_seconds=time.perf_counter() - started,
            acquisition_method=acquisition_method,
            acquisition_timestamp=acquisition_timestamp,
        )
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        if isinstance(exc, (InputValidationError, AcquisitionError)):
            raise
        raise AcquisitionError("conversion", "Workbook conversion failed") from exc
    finally:
        if book is not None:
            book.close()
        if csv_temp is not None:
            csv_temp.unlink(missing_ok=True)


def write_metadata(result: ConversionResult, path: Path) -> None:
    """Atomically save only observed, non-record-level dataset metadata."""

    metadata = {
        "dataset_name": DATASET_NAME,
        "official_source_url": SOURCE_URL,
        "license": LICENSE,
        "acquisition_timestamp": result.acquisition_timestamp,
        "acquisition_method": result.acquisition_method,
        "original_filename": result.workbook.name,
        "original_file_size_bytes": result.workbook_size,
        "original_sha256": result.workbook_sha256,
        "worksheet_names": list(result.worksheet_counts),
        "record_count_per_worksheet": result.worksheet_counts,
        "combined_record_count": result.combined_count,
        "column_count": len(EXPECTED_COLUMNS),
        "column_names": list(EXPECTED_COLUMNS),
        "generated_csv_filename": result.csv_path.name,
        "generated_csv_file_size_bytes": result.csv_size,
        "generated_csv_sha256": result.csv_sha256,
        "conversion_duration_seconds": round(result.duration_seconds, 3),
        "conversion_status": "success",
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            prefix=".metadata-",
            suffix=".json",
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            json.dump(metadata, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
