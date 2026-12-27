"""Run approved read-only SQL analysis and publish aggregate reports."""

import argparse
import sys

from datarefine.analysis.query_runner import AnalysisError, execute_analysis
from datarefine.analysis.reporting import publish_analysis
from datarefine.config import load_settings


def main() -> int:
    """Return meaningful, credential-safe exit codes."""

    parser = argparse.ArgumentParser(description="Run DataRefine SQL business analysis")
    parser.add_argument("--min-sales-units", type=int, default=100)
    args = parser.parse_args()
    try:
        execution = execute_analysis(args.min_sales_units)
        summary = publish_analysis(load_settings().project_root, execution)
    except (AnalysisError, ValueError, FileNotFoundError) as exc:
        print(f"Analysis rejected: {type(exc).__name__}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - driver errors may include credentials
        print(f"Analysis failed: {type(exc).__name__}", file=sys.stderr)
        return 3
    bridge = summary["financial_bridge"]
    print(
        f"Analysis passed: rows={summary['database_rows']:,}; "
        f"gross={bridge['gross_candidate_sales']}; "
        f"cancellation={bridge['cancellation_value']}; "
        f"net={bridge['net_candidate_sales']}; outputs={len(summary['outputs'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
