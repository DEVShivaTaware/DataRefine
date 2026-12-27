"""Independently audit a completed cleaning run and publish quality reports."""

import logging
import sys

from datarefine.audit import AuditError, audit_dataset
from datarefine.config import load_settings
from datarefine.validation import InputValidationError

LOGGER = logging.getLogger(__name__)


def main() -> int:
    """Run the audit with sanitized console and local failure messages."""

    try:
        settings = load_settings()
        settings.logs_dir.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=settings.logs_dir / "audit.log", encoding="utf-8",
            level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
            force=True,
        )
        result = audit_dataset(settings)
    except (AuditError, InputValidationError, OSError, KeyError, ValueError, TypeError) as exc:
        LOGGER.error("Audit failed: type=%s", type(exc).__name__)
        print("DataRefine audit failed; no successful report was published", file=sys.stderr)
        return 3
    except Exception as exc:  # noqa: BLE001 - sanitize the CLI boundary
        LOGGER.error("Audit failed: type=%s", type(exc).__name__)
        print("DataRefine audit failed unexpectedly", file=sys.stderr)
        return 4
    rows = result["row_reconciliation"]
    print(
        f"Audit passed: raw={rows['raw']:,}; retained={rows['retained']:,}; "
        f"removed={rows['removed']:,}; quarantined={rows['quarantined']:,}; "
        f"duration={result['audit_execution_duration_seconds']:.3f}s"
    )
    LOGGER.info("Audit passed: raw=%d retained=%d removed=%d quarantined=%d", rows["raw"], rows["retained"], rows["removed"], rows["quarantined"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
