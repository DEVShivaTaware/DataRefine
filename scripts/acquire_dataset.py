"""Acquire and convert the official Online Retail II workbook."""

import logging
import sys

from datarefine.acquisition import (
    SOURCE_URL,
    AcquisitionError,
    acquire_workbook,
    convert_workbook,
    write_metadata,
)
from datarefine.config import load_settings
from datarefine.validation import InputValidationError


def main() -> int:
    """Run the acquisition phase and report privacy-safe outcomes."""

    settings = load_settings()
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=settings.logs_dir / "acquisition.log",
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        force=True,
    )
    logger = logging.getLogger(__name__)
    try:
        workbook, method = acquire_workbook(settings)
        result = convert_workbook(settings, workbook, method)
        write_metadata(result, settings.reports_dir / "quality" / "dataset_metadata.json")
    except (InputValidationError, AcquisitionError) as exc:
        logger.error("Acquisition failed: code=%s", exc.code)
        print(f"DataRefine error: {exc}", file=sys.stderr)
        if isinstance(exc, AcquisitionError) and exc.code == "download":
            print(f"Download the workbook manually from {SOURCE_URL}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - sanitize errors at the CLI boundary
        logger.error("Acquisition failed: type=%s", type(exc).__name__)
        print("DataRefine error: acquisition or conversion failed", file=sys.stderr)
        return 1

    print(f"Workbook: {result.workbook.name} ({result.workbook_size} bytes)")
    for sheet_name, count in result.worksheet_counts.items():
        print(f"{sheet_name}: {count} records")
    print(f"Combined records: {result.combined_count}")
    print(f"CSV: {result.csv_path.name} ({result.csv_size} bytes)")
    print(f"Conversion duration: {result.duration_seconds:.3f} seconds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
