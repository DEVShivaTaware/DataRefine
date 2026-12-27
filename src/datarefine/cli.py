"""Command-line interface for the audited DataRefine pipeline."""

import argparse
import sys

from datarefine.config import load_settings
from datarefine.pipeline import (
    PipelineInputError,
    PipelineLockError,
    doctor,
    plan,
    run,
    safe_error,
    status,
)
from datarefine.validation import InputValidationError


def build_parser() -> argparse.ArgumentParser:
    """Create the supported, intentionally small command surface."""

    parser = argparse.ArgumentParser(prog="python -m datarefine", description="Run and inspect the Online Retail II pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    execute = commands.add_parser("run", help="execute the validated pipeline")
    execute.add_argument("--input", help="approved raw Online Retail II CSV path")
    execute.add_argument("--dry-run", action="store_true", help="show validation and reuse plan without writing")
    commands.add_parser("doctor", help="check local prerequisites without writing")
    commands.add_parser("status", help="inspect existing artifact identities without writing")
    commands.add_parser("gui", help="open the optional desktop report viewer")
    for name in ("doctor", "status", "run"):
        commands.choices[name].add_argument("--events", action="store_true", help="emit JSON Lines")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Execute one CLI command with privacy-safe errors and meaningful status."""

    args = build_parser().parse_args(argv)
    try:
        if args.command == "gui":
            try:
                from datarefine.gui.application import launch
            except (ImportError, OSError):
                print('Install desktop support with python -m pip install -e ".[gui]"',
                      file=sys.stderr)
                return 1
            return launch()
        if args.events:
            from datarefine.pipeline_events import execute

            return execute(args)
        if args.command == "doctor":
            checks = doctor()
            for item in checks:
                print(f"{item['status'].upper():7} {item['name']}: {item['detail'] if item['status'] == 'passed' else 'see project configuration or service state'}")
            return 1 if any(item["status"] == "blocked" for item in checks) else 0
        if args.command == "status":
            state = status()
            print(f"Last successful run: {state['last_successful_run'] or 'none'}")
            for stage in state["stages"]:
                print(f"{stage['stage']}: {stage['action']} ({stage['reason']})")
            print(f"Executive report current: {state['executive_report_available']}")
            return 0
        if args.dry_run:
            settings = load_settings()
            print("Duplicate policy: flag")
            print(f"Input: {settings.raw_dir / 'online_retail_ii.csv'}")
            print(f"Outputs: {settings.processed_dir}, {settings.reports_dir}")
            prerequisites = doctor()
            for item in prerequisites:
                if item["status"] != "passed":
                    print(f"Prerequisite {item['name']}: {item['status']}")
            stages = plan(args.input)
            for stage in stages:
                print(f"{stage['stage']}: {stage['action']} ({stage['reason']})")
            return 1 if any(item["status"] == "blocked" for item in prerequisites) or any(stage["action"] == "blocked" for stage in stages) else 0
        report = run(args.input)
        print(f"Pipeline: {report['status']} in {report['duration_seconds']:.3f}s")
        if report["status"] == "completed":
            print(f"Processed records: {report['processed_record_count']}")
            print(f"Loaded records: {report['loaded_record_count']}")
            print(f"Financial reconciliation: {report['financial_reconciliation_status']}")
            print(f"SQL reports: {report['sql_analytical_query_count']}; charts: {report['chart_count']}")
            print("Executive PDF: reports/analysis/executive_findings.pdf")
            return 0
        print(f"Failed stage: {next((s['title'] for s in report['stages'] if s['status'] == 'failed'), 'unknown')}", file=sys.stderr)
        return 1
    except (PipelineInputError, PipelineLockError, InputValidationError) as exc:
        print(f"DataRefine error: {exc}", file=sys.stderr)
        return 1
    except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - sanitize at CLI boundary
        print(f"DataRefine error: {safe_error(exc)}", file=sys.stderr)
        return 130 if isinstance(exc, KeyboardInterrupt) else 1
