"""Validate SQL outputs and publish business charts plus executive reports."""

import json
import logging
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from datarefine.analysis.executive import create_executive_reports
from datarefine.analysis.query_runner import QUERIES
from datarefine.analysis.visualization import (
    VisualizationError,
    assert_output_directory,
    concentration_chart,
    load_validated_analysis,
    monthly_chart,
    product_chart,
    sha256_file,
)
from datarefine.config import load_settings
from datarefine.currency import CURRENCY, CURRENCY_NOTE

CHART_BASES = (
    "monthly_sales_performance", "top_10_product_performance",
    "product_sales_concentration",
)
LOGGER = logging.getLogger(__name__)


def _publish(staged_charts: Path, staged_analysis: Path, root: Path) -> None:
    """Replace fixed approved outputs, restoring prior files on a publish error."""

    destination_charts = root / "reports" / "charts"
    destination_analysis = root / "reports" / "analysis"
    assert_output_directory(root, destination_charts, "charts")
    assert_output_directory(root, destination_analysis, "analysis")
    destination_charts.mkdir(parents=True, exist_ok=True)
    destination_analysis.mkdir(parents=True, exist_ok=True)
    pairs = [
        (staged_charts / f"{base}.{extension}", destination_charts / f"{base}.{extension}")
        for base in CHART_BASES for extension in ("png", "svg")
    ]
    pairs += [
        (staged_analysis / name, destination_analysis / name)
        for name in ("executive_findings.md", "executive_findings.pdf")
    ]
    pairs.append((staged_charts / "visualization_manifest.json", destination_charts / "visualization_manifest.json"))
    backup = staged_charts.parent / "backup"
    backup.mkdir()
    completed = []
    try:
        for index, (source, target) in enumerate(pairs):
            prior = backup / str(index)
            existed = target.exists()
            if existed:
                shutil.copy2(target, prior)
            os.replace(source, target)
            completed.append((target, prior if existed else None))
    except OSError as exc:
        for target, prior in reversed(completed):
            if prior is None:
                target.unlink(missing_ok=True)
            else:
                os.replace(prior, target)
        raise VisualizationError("Output publication failed") from exc


def generate(root: Path) -> dict:
    """Generate all Phase 6 outputs from validated, identity-bound SQL data."""

    total_started = time.perf_counter()
    validation_started = time.perf_counter()
    analysis = load_validated_analysis(root)
    validation_seconds = round(time.perf_counter() - validation_started, 3)
    with tempfile.TemporaryDirectory(prefix="visualization_", dir=root / "reports") as temporary:
        stage = Path(temporary)
        charts = stage / "charts"
        reports = stage / "analysis"
        charts.mkdir()
        reports.mkdir()
        rendered = {
            "monthly_sales_performance": monthly_chart(analysis.tables[QUERIES[0]], charts),
            "top_10_product_performance": product_chart(analysis.tables[QUERIES[2]], charts),
            "product_sales_concentration": concentration_chart(analysis.tables[QUERIES[7]], charts),
        }
        executive = create_executive_reports(analysis, root, reports)
        settings = load_settings()
        settings.logs_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(reports / executive["preview"], settings.logs_dir / "executive_pdf_preview.png")
        manifest = {
            "currency": CURRENCY,
            "currency_note": CURRENCY_NOTE,
            "visualization_run_id": uuid4().hex,
            "analysis_run_id": analysis.analysis_run_id,
            "analysis_run_id_definition": "SHA-256 of the validated analysis_summary.json bytes",
            "database_loading_run_id": analysis.summary["database_run_id"],
            "audit_run_id": analysis.summary["audit_run_id"],
            "processed_sha256": analysis.summary["processed_sha256"],
            "analytical_input_sha256": analysis.input_checksums,
            "charts": rendered,
            "executive_reports": {key: value for key, value in executive.items() if key != "preview"},
            "metric_definitions": {
                "gross_candidate_sales": "Positive sale_candidate line amounts",
                "cancellation_value": "Absolute negative cancellation_candidate line amounts; not matched returns",
                "net_candidate_sales": "Gross candidate sales minus cancellation value",
                "product_concentration": "Cumulative share of qualifying gross by descending stock-code sales",
            },
            "validation": {
                "analysis_csv_checksums": True,
                "audited_database_identity": True,
                "monetary_totals": True,
                "monthly_order": True,
                "concentration_non_decreasing": True,
                "pdf_one_page_a4": True,
                "image_formats_and_resolution": True,
            },
            "durations_seconds": {
                "input_validation": validation_seconds,
                "monthly_chart": rendered["monthly_sales_performance"]["duration_seconds"],
                "product_chart": rendered["top_10_product_performance"]["duration_seconds"],
                "concentration_chart": rendered["product_sales_concentration"]["duration_seconds"],
                "executive_reports": executive["duration_seconds"],
                "total": round(time.perf_counter() - total_started, 3),
            },
            "remaining_limitations": [
                "Candidate amounts are not audited accounting revenue.",
                "Cancellations are not matched to original purchases.",
                "First and last observed months are partial; missing customer identifiers limit attribution.",
                "Image metadata and runtime durations can vary between runs; plotted data and ordering are deterministic.",
            ],
        }
        manifest_path = charts / "visualization_manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if not all((charts / f"{base}.{extension}").stat().st_size > 1000 for base in CHART_BASES for extension in ("png", "svg")):
            raise VisualizationError("Chart output is incomplete")
        if any(sha256_file(charts / value[extension]) != value[f"{extension}_sha256"] for value in rendered.values() for extension in ("png", "svg")):
            raise VisualizationError("Chart output checksum is invalid")
        _publish(charts, reports, root)
    return manifest


def main() -> int:
    """Run without exposing filenames, credentials, or SQL errors on failure."""

    try:
        root = load_settings().project_root
        root.joinpath("logs").mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=root / "logs" / "visualization.log", level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(message)s", force=True)
        manifest = generate(root)
    except (VisualizationError, ValueError, OSError, KeyError) as exc:
        LOGGER.error("Visualization rejected: type=%s", type(exc).__name__)
        print(f"Visualization rejected: {type(exc).__name__}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - do not echo sensitive driver errors
        LOGGER.error("Visualization failed: type=%s", type(exc).__name__)
        print(f"Visualization failed: {type(exc).__name__}", file=sys.stderr)
        return 3
    LOGGER.info("Visualization completed: charts=3")
    print(f"Visualization complete: charts=3; reports=2; duration={manifest['durations_seconds']['total']:.3f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
