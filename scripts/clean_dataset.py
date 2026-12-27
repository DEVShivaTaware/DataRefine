"""Run the approved, privacy-safe Phase 3 cleaning pipeline."""

import argparse
import json
import logging
import os
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from datarefine.acquisition import sha256_file
from datarefine.cleaning.models import CleaningOptions
from datarefine.cleaning.pipeline import CleaningError, run_cleaning
from datarefine.cleaning.privacy import load_hmac_key
from datarefine.config import load_settings
from datarefine.validation import InputValidationError


def _atomic_json(path: Path, data: dict[str, object]) -> None:
    """Write complete aggregate JSON through a temporary file."""

    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main() -> int:
    """Validate configuration, clean, reconcile, and write aggregate reports."""

    parser = argparse.ArgumentParser(description="Clean Online Retail II source records")
    parser.add_argument(
        "--duplicate-policy", choices=("flag", "remove", "error"), default="flag"
    )
    parser.add_argument("--iqr-multiplier", type=float, default=1.5)
    args = parser.parse_args()
    started = time.perf_counter()
    try:
        settings = load_settings()
        key = load_hmac_key()
        options = CleaningOptions(args.duplicate_policy, args.iqr_multiplier)
    except (ValueError, OSError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=settings.logs_dir / "cleaning.log",
        encoding="utf-8",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        force=True,
    )
    logger = logging.getLogger(__name__)
    print("Validating and cleaning the verified source dataset...")
    try:
        result = run_cleaning(settings, options, key)
        cleaning_run_id = uuid4().hex
        processed_sha256 = sha256_file(result.processed_path)
        rejected_sha256 = sha256_file(result.rejected_path)
        report_dir = settings.reports_dir / "quality"
        _atomic_json(
            report_dir / "cleaning_operations.json",
            {
                "generated_at_utc": datetime.now(UTC).isoformat(),
                "cleaning_run_id": cleaning_run_id,
                "source_sha256": result.source_sha256,
                "processed_sha256": processed_sha256,
                "rejected_sha256": rejected_sha256,
                "cleaning_configuration": {
                    "duplicate_policy": options.duplicate_policy,
                    "iqr_multiplier": options.iqr_multiplier,
                },
                "duplicate_policy": options.duplicate_policy,
                "input_rows": result.input_rows,
                "retained_rows": result.retained_rows,
                "quarantined_rows": result.quarantined_rows,
                "removed_rows": result.removed_rows,
                "missing_customer_rows": result.missing_customer_rows,
                "missing_description_before": result.missing_description_before,
                "missing_description_after": result.missing_description_after,
                "descriptions_recovered": result.descriptions_recovered,
                "distinct_customer_keys": result.distinct_customer_keys,
                "duplicate_flags": result.duplicate_flags,
                "classification_counts": result.classification_counts,
                "text_changed_rows_by_column": result.text_changed_rows,
                "quantity_outliers": result.quantity_outliers,
                "price_outliers": result.price_outliers,
                "retained_line_amount_total": str(result.retained_total),
                "execution_duration_seconds": round(time.perf_counter() - started, 3),
                "operations": [operation.to_dict() for operation in result.operations],
            },
        )
        _atomic_json(
            report_dir / "duplicate_policy_comparison.json",
            {
                "cleaning_run_id": cleaning_run_id,
                "source_sha256": result.source_sha256,
                "processed_sha256": processed_sha256,
                "rejected_sha256": rejected_sha256,
                "population": "Rows with valid essential fields; quarantine excluded from both policies",
                "flag": {
                    "rows": result.flag_valid_rows,
                    "signed_line_amount_total": str(result.flag_total),
                },
                "remove": {
                    "rows": result.remove_valid_rows,
                    "signed_line_amount_total": str(result.remove_total),
                },
                "duplicate_rows_after_first": result.duplicate_flags,
                "difference_signed_line_amount": str(result.flag_total - result.remove_total),
                "note": "These are signed line amounts, not final revenue; repeated rows may be legitimate.",
            },
        )
    except (CleaningError, InputValidationError, OSError, KeyError, ValueError) as exc:
        logger.error("Cleaning failed: type=%s", type(exc).__name__)
        print("DataRefine error: cleaning failed; inspect local log for error type", file=sys.stderr)
        return 3
    except Exception as exc:  # noqa: BLE001 - sanitize the CLI privacy boundary
        logger.error("Cleaning failed: type=%s", type(exc).__name__)
        print("DataRefine error: unexpected cleaning failure", file=sys.stderr)
        return 4
    for operation in result.operations:
        logger.info(
            "Step=%s affected=%d flagged=%d removed=%d quarantined=%d duration=%.3f",
            operation.step_name,
            operation.rows_affected,
            operation.rows_flagged,
            operation.rows_removed,
            operation.rows_quarantined,
            operation.execution_duration_seconds,
        )
    logger.info("Cleaning completed: input=%d retained=%d quarantined=%d removed=%d", result.input_rows, result.retained_rows, result.quarantined_rows, result.removed_rows)
    print(
        f"Input={result.input_rows:,}; retained={result.retained_rows:,}; "
        f"quarantined={result.quarantined_rows:,}; removed={result.removed_rows:,}; "
        f"duration={time.perf_counter() - started:.3f}s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
