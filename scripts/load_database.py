"""Load the approved processed dataset through the restricted writer role."""

import logging
import sys

from datarefine.config import load_database_settings, load_settings
from datarefine.database.connection import DatabaseError
from datarefine.database.load_validation import LoadValidationError
from datarefine.database.loader import ConcurrentLoadError, load_database

LOGGER = logging.getLogger(__name__)


def main() -> int:
    """Execute a sanitized, repeatable database load with meaningful exit codes."""

    try:
        settings = load_settings()
        database = load_database_settings()
    except (ValueError, OSError):
        print("Database loading configuration is missing or invalid", file=sys.stderr)
        return 2
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=settings.logs_dir / "database_load.log", encoding="utf-8",
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        force=True,
    )
    try:
        result = load_database(settings, database)
    except ConcurrentLoadError:
        LOGGER.error("Concurrent database load rejected")
        print("Another database load is already in progress", file=sys.stderr)
        return 4
    except LoadValidationError as exc:
        LOGGER.error("Database load input rejected: type=%s", type(exc).__name__)
        print(f"Database load rejected: {exc}", file=sys.stderr)
        return 3
    except (DatabaseError, OSError) as exc:
        LOGGER.error("Database load failed: type=%s", type(exc).__name__)
        print("Database load failed; inspect the sanitized local log", file=sys.stderr)
        return 5
    except Exception as exc:  # noqa: BLE001 - sanitize driver boundaries
        LOGGER.error("Database load failed: type=%s", type(exc).__name__)
        print("Unexpected database load failure", file=sys.stderr)
        return 6
    print(
        f"Outcome={result.outcome}; lines={result.reconciliation.table_counts['transaction_items']:,}; "
        f"customers={result.reconciliation.table_counts['customers']:,}; "
        f"products={result.reconciliation.table_counts['products']:,}; "
        f"invoices={result.reconciliation.table_counts['invoices']:,}; "
        f"duration={result.durations['total']:.3f}s"
    )
    LOGGER.info("Database load outcome=%s lines=%d duration=%.3f", result.outcome, result.reconciliation.table_counts["transaction_items"], result.durations["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
