"""Run one cold pipeline in a disposable Compose project and workspace."""

import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from dotenv import dotenv_values

from datarefine.acquisition import sha256_file
from datarefine.config import load_database_settings, load_settings
from datarefine.database.connection import transaction
from datarefine.database.docker import _run, find_docker, verify_binding
from datarefine.isolated import copy_project as _copy_project
from datarefine.pipeline_state import read_json, validate_stage

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "postgres:17.12-bookworm"


def _snapshot() -> dict:
    """Read only production identities, retaining secret values only in memory."""

    settings = load_settings()
    database = load_database_settings()
    source = validate_stage("acquisition", settings)
    audit = validate_stage("audit", settings)
    loaded = validate_stage("database_load", settings, database)
    validate_stage("visualization", settings, database)
    docker = find_docker()
    verify_binding(docker, ROOT, database.port)
    health = _run(docker, ["inspect", "--format", "{{.State.Health.Status}}", "datarefine-postgres"], ROOT)
    if health != "healthy":
        raise RuntimeError("Production PostgreSQL is not healthy")
    with transaction(database, "analyst") as connection, connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*), COALESCE(SUM(line_amount),0) FROM datarefine.transaction_items")
        count, signed = cursor.fetchone()
    credentials = dotenv_values(ROOT / ".env")
    secret_keys = ("CUSTOMER_HMAC_KEY", "POSTGRES_PASSWORD", "DB_MIGRATION_PASSWORD", "DB_WRITER_PASSWORD", "DB_ANALYST_PASSWORD")
    return {
        "source_sha256": source["generated_csv_sha256"],
        "workbook_sha256": source["original_sha256"],
        "processed_sha256": audit["processed_sha256"],
        "database_run_id": loaded["run_id"],
        "transaction_rows": count,
        "signed_line_amount": str(Decimal(signed)),
        "secrets": {key: credentials.get(key) for key in secret_keys},
    }


def _port() -> int:
    """Find a currently free loopback port; setup validates it again."""

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _identity(root: Path, project: str, port: int, production_port: int) -> None:
    """Refuse any resource that could alias the production environment."""

    temporary = Path(tempfile.gettempdir()).resolve()
    if (not root.resolve().is_relative_to(temporary)
            or not re.fullmatch(r"datarefine-isolated-[a-f0-9]{8}", project)
            or production_port == port
            or not 1 <= port <= 65535):
        raise ValueError("Isolation identity is invalid")
    docker = find_docker()
    containers = _run(docker, ["ps", "-a", "--filter", f"label=com.docker.compose.project={project}", "--format", "{{.Names}}"], ROOT)
    volumes = _run(docker, ["volume", "ls", "-q", "--filter", f"name={project}_postgres_data"], ROOT)
    if containers or volumes:
        raise ValueError("Isolated Docker identity already exists")


def main() -> int:
    """Measure a clean run, verify production preservation, and remove owned resources."""

    started = time.monotonic()
    before = _snapshot()
    project = f"datarefine-isolated-{secrets.token_hex(4)}"
    destination = Path(tempfile.gettempdir()) / project
    production_port = load_database_settings().port
    port = _port()
    if port == production_port or destination.exists():
        raise RuntimeError("Isolated port or workspace conflicts with production")
    _identity(destination, project, port, production_port)
    docker = find_docker()
    image_present = bool(_run(docker, ["image", "ls", "-q", IMAGE], ROOT))
    result: dict = {"status": "failed", "project": project, "started_at_utc": datetime.now(UTC).isoformat(), "included": {"dataset_download": False, "excel_conversion": True, "docker_image_download": not image_present, "database_setup": True, "dependency_installation": False, "workspace_copy": True}}
    created = False
    cleanup_ok = False
    try:
        destination.mkdir()
        created = True
        _copy_project(destination, project, port)
        if sha256_file(destination / "data/raw/online_retail_II.xlsx") != before["workbook_sha256"]:
            raise RuntimeError("Isolated workbook copy changed")
        environment = {key: value for key, value in os.environ.items() if not key.startswith(("POSTGRES_", "DB_", "DATAREFINE_")) and key != "CUSTOMER_HMAC_KEY"}
        environment["PYTHONPATH"] = str(destination / "src")
        environment["PYTHONNOUSERSITE"] = "1"
        with (destination / "benchmark_console.log").open("w", encoding="utf-8") as output:
            completed = subprocess.run([sys.executable, "-m", "datarefine", "run"], cwd=destination, env=environment, stdout=output, stderr=subprocess.STDOUT, timeout=2400, check=False)
        report_path = destination / "reports/pipeline/pipeline_run_summary.json"
        if completed.returncode or not report_path.is_file():
            raise RuntimeError("Isolated pipeline did not complete")
        isolated = read_json(report_path)
        if (isolated.get("status") != "completed"
                or isolated.get("source_sha256") != before["source_sha256"]
                or isolated.get("processed_record_count") != before["transaction_rows"]
                or isolated.get("loaded_record_count") != before["transaction_rows"]
                or isolated.get("financial_reconciliation_status") != "passed"):
            raise RuntimeError("Isolated pipeline reconciliation failed")
        result.update({"status": "passed", "orchestration_run_id": isolated["pipeline_run_id"], "pipeline_duration_seconds": isolated["duration_seconds"], "stages": [{"key": stage["key"], "status": stage["status"], "duration_seconds": stage["duration_seconds"]} for stage in isolated["stages"]], "processed_record_count": isolated["processed_record_count"], "loaded_record_count": isolated["loaded_record_count"], "financial_reconciliation_status": isolated["financial_reconciliation_status"], "analytical_query_count": isolated["sql_analytical_query_count"], "chart_count": isolated["chart_count"]})
    except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - benchmark boundary
        result["failure_type"] = type(exc).__name__
    finally:
        result["complete_elapsed_seconds"] = round(time.monotonic() - started, 3)
        result["completed_at_utc"] = datetime.now(UTC).isoformat()
        if created:
            down = subprocess.run([str(docker), "compose", "--env-file", ".env", "-f", "compose.yaml", "down", "--volumes"], cwd=destination, capture_output=True, text=True, timeout=180, check=False)
            cleanup_ok = down.returncode == 0
            if cleanup_ok and destination.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()) and destination.name == project:
                shutil.rmtree(destination)
        result["isolated_cleanup_passed"] = cleanup_ok
        after = _snapshot()
        result["production_preservation"] = {key: before[key] == after[key] for key in ("source_sha256", "workbook_sha256", "processed_sha256", "database_run_id", "transaction_rows", "signed_line_amount")}
        result["production_preservation"]["secrets_unchanged"] = before["secrets"] == after["secrets"]
        result["production_preservation"]["postgres_healthy"] = True
        result["separate_database_storage"] = f"{project}_postgres_data"
        path = ROOT / "reports/quality/reproducibility_benchmark.json"
        path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0 if result["status"] == "passed" and cleanup_ok and all(result["production_preservation"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
