"""Single-command orchestration around the audited standalone stages."""

import importlib.metadata
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from datarefine.acquisition import CSV_NAME, WORKBOOK_NAME, sha256_file
from datarefine.cleaning.privacy import load_hmac_key
from datarefine.config import Settings, load_database_settings, load_settings
from datarefine.database.docker import find_docker, verify_docker
from datarefine.pipeline_models import STAGES, PipelineResult, StageResult
from datarefine.pipeline_publication import (
    SUPPLEMENT,
    checked,
    distribution,
    generator,
    preserve,
)
from datarefine.pipeline_state import (
    INPUT_PATHS,
    LEGACY_REUSE,
    OUTPUT_PATHS,
    artifact_hashes,
    component_run_id,
    fingerprint,
    read_cache,
    read_json,
    validate_stage,
    write_cache,
)
from datarefine.runtime import FROZEN, command
from datarefine.validation import validate_csv_file, validate_input_file


class PipelineInputError(ValueError):
    """Static, privacy-safe invalid input error."""


class PipelineLockError(RuntimeError):
    """An active orchestrator owns the output lock."""


def utc_now() -> str:
    """Return an ISO timestamp suitable for local reports."""

    return datetime.now(UTC).isoformat()


def safe_error(exc: BaseException) -> str:
    """Only expose exception type; exception messages can contain credentials."""

    return type(exc).__name__


@contextmanager
def pipeline_lock(root: Path) -> Iterator[None]:
    """Hold a one-byte nonblocking OS lock, automatically released on process exit."""

    path = checked(root,"logs/pipeline.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        stream = path.open("a+b")
    except PermissionError as exc:
        raise PipelineLockError("Another pipeline run holds the execution lock") from exc
    with stream:
        try:
            stream.seek(0)
            empty = stream.read(1) == b""
            if empty:
                stream.seek(0)
                stream.write(b"0")
                stream.flush()
        except PermissionError as exc:
            raise PipelineLockError("Another pipeline run holds the execution lock") from exc
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise PipelineLockError("Another pipeline run holds the execution lock") from exc
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _requirements(root: Path) -> list[str]:
    names = []
    files = ("requirements.txt",) if FROZEN else ("requirements.txt", "requirements-dev.txt")
    for filename in files:
        for line in (root / filename).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith(("#", "-r ")):
                name, separator, version = line.partition("==")
                if not separator or importlib.metadata.version(name) != version:
                    raise ValueError("A pinned project dependency is unavailable or has changed")
                names.append(name)
    return names


def _input_path(settings: Settings, requested: str | None) -> Path:
    expected = settings.raw_dir / CSV_NAME
    if requested is None:
        return expected
    path = Path(requested)
    if ".." in path.parts:
        raise PipelineInputError("--input cannot contain parent-directory traversal")
    if not path.is_absolute():
        path = settings.project_root / path
    if path.is_symlink() or path.resolve() != expected.resolve():
        raise PipelineInputError("--input must identify the approved raw Online Retail II CSV")
    validate_input_file(path, settings.raw_dir, (".csv",), settings.max_input_file_size_bytes)
    return path


def _checks(settings: Settings, include_runtime: bool, *, quick: bool = False) -> list[dict[str, str]]:
    checks = []

    def check(name: str, action: object, warning: bool = False) -> None:
        try:
            detail = action()  # type: ignore[operator]
            checks.append({"name": name, "status": "passed", "detail": str(detail) if isinstance(detail, (bool, int, str)) else "ready"})
        except Exception as exc:  # noqa: BLE001 - no external exception text
            checks.append({"name": name, "status": "warning" if warning else "blocked", "detail": safe_error(exc)})

    check("Python", lambda: sys.version_info >= (3, 11) or (_ for _ in ()).throw(ValueError()))
    if FROZEN:
        check("Packaged runtime", lambda: Path(sys.executable).resolve(strict=True))
    else:
        check("Virtual environment", lambda: sys.prefix != sys.base_prefix or (_ for _ in ()).throw(ValueError()))
    check("Dependencies", lambda: f"{len(_requirements(settings.project_root))} pinned packages")
    check("Project configuration", lambda: all((settings.project_root / p).is_file() for p in ("pyproject.toml", "compose.yaml", ".env", "requirements.txt")) or (_ for _ in ()).throw(FileNotFoundError()))
    check("HMAC configuration", lambda: len(load_hmac_key()) >= 32 or (_ for _ in ()).throw(ValueError()))
    check("Database configuration", load_database_settings)
    check("Required directories", lambda: all((settings.project_root / p).is_dir() and os.access(settings.project_root / p, os.W_OK) for p in ("data/raw", "data/processed", "data/rejected", "reports", "logs")) or (_ for _ in ()).throw(ValueError()))
    check("Disk space", lambda: f"{shutil.disk_usage(settings.project_root).free // (1024 ** 3)} GiB free" if shutil.disk_usage(settings.project_root).free >= 2 * 1024 ** 3 else (_ for _ in ()).throw(ValueError()))
    if not quick:
        check("Source dataset", lambda: validate_stage("acquisition", settings), warning=True)
    check("Docker CLI", find_docker)
    check("Docker Compose and engine", lambda: verify_docker(find_docker(), settings.project_root), warning=not include_runtime)
    if include_runtime:
        check("PostgreSQL and roles", lambda: validate_stage("database_setup", settings, load_database_settings()), warning=True)
    return checks


def doctor() -> list[dict[str, str]]:
    """Check prerequisites without changing project or database state."""

    return _checks(load_settings(), include_runtime=True)


def _current(key: str, settings: Settings, cache: dict, database: object) -> tuple[bool, str, dict, dict[str, str]]:
    """Validate an existing stage and its cached transformation identity."""

    try:
        report = validate_stage(key, settings, database)
        outputs = artifact_hashes(settings.project_root, OUTPUT_PATHS.get(key, ()))
        if key in {"acquisition", "raw_validation", "database_setup"}:
            return True, "validated", report, outputs
        identity = fingerprint(key, settings)
        old = cache.get("stages", {}).get(key)
        if old is not None:
            if old.get("fingerprint") != identity or old.get("outputs") != outputs:
                return False, "identity_changed", report, outputs
            if key=="profiling":
                try:
                    distribution(settings.project_root, report, outputs,
                                 cache.get("distribution", {"generator":generator(settings.project_root)}))
                except Exception:  # noqa: BLE001 - rebuild invalid distributions
                    return False,"distribution_required",report,outputs
            return True, "cache_valid", report, outputs
        if key in LEGACY_REUSE:
            return True, "audited_legacy", report, outputs
        return False, "no_code_identity", report, outputs
    except Exception as exc:  # noqa: BLE001 - caller gets sanitized reason
        return False, safe_error(exc), {}, {}


def _run_script(root: Path, script: str) -> None:
    """Run an existing stage without capturing its potentially sensitive output."""

    entry = checked(root, "scripts/" + script)
    with tempfile.TemporaryFile() as sink:
        completed = subprocess.run(
            command("--stage", script) if FROZEN else [sys.executable, str(entry)], cwd=root,
            stdin=subprocess.DEVNULL, stdout=sink, stderr=sink, check=False, timeout=1800,
        )
    if completed.returncode:
        raise RuntimeError(f"Stage script exited with code {completed.returncode}")


def _guard_acquisition(settings: Settings) -> None:
    """Refuse replacement of a present source with failed identity validation."""

    csv_path = settings.raw_dir / CSV_NAME
    if csv_path.exists() or csv_path.is_symlink():
        raise PipelineInputError("Existing source CSV failed identity validation; refusing overwrite")
    metadata_path = settings.project_root / "reports/quality/dataset_metadata.json"
    workbook = settings.raw_dir / WORKBOOK_NAME
    if (metadata_path.is_file() and workbook.is_file()
            and (workbook.is_symlink() or sha256_file(workbook) != read_json(metadata_path).get("original_sha256"))):
        raise PipelineInputError("Existing workbook differs from recorded source identity")


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _write_text(path: Path, value: str) -> None:
    """Atomically publish a readable report."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(value)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _summary(result: PipelineResult, root: Path) -> dict:
    source = read_json(root / "reports/quality/dataset_metadata.json") if (root / "reports/quality/dataset_metadata.json").is_file() else {}
    cleaning = read_json(root / "reports/quality/cleaning_operations.json") if (root / "reports/quality/cleaning_operations.json").is_file() else {}
    audit = read_json(root / "reports/quality/cleaning_summary.json") if (root / "reports/quality/cleaning_summary.json").is_file() else {}
    loading = read_json(root / "reports/quality/database_load_summary.json") if (root / "reports/quality/database_load_summary.json").is_file() else {}
    analysis = read_json(root / "reports/analysis/analysis_summary.json") if (root / "reports/analysis/analysis_summary.json").is_file() else {}
    visual = read_json(root / "reports/charts/visualization_manifest.json") if (root / "reports/charts/visualization_manifest.json").is_file() else {}
    benchmark_path = root / "reports/quality/reproducibility_benchmark.json"
    benchmark = read_json(benchmark_path) if benchmark_path.is_file() else {}
    preservation = benchmark.get("production_preservation", {})
    cold_verified = (benchmark.get("status") == "passed"
                     and benchmark.get("isolated_cleanup_passed") is True
                     and len(preservation) >= 8 and all(preservation.values()))
    return {
        "pipeline_run_id": result.run_id, "status": result.status,
        "started_at_utc": result.started_at_utc, "completed_at_utc": result.completed_at_utc,
        "duration_seconds": result.duration_seconds, "stages": [stage.as_dict() for stage in result.stages],
        "component_run_ids": {stage.key: stage.component_run_id for stage in result.stages if stage.component_run_id},
        "source_sha256": source.get("generated_csv_sha256"), "processed_sha256": cleaning.get("processed_sha256"),
        "database_loading_run_id": loading.get("run_id"), "input_record_count": source.get("combined_record_count"),
        "processed_record_count": cleaning.get("retained_rows"), "loaded_record_count": loading.get("loaded_record_count"),
        "retention_percentage": audit.get("retention_percentage"),
        "financial_reconciliation_status": "passed" if audit.get("overall_audit_status") == "passed" and loading.get("financial_reconciliation", {}).get("difference") == "0.000" else "unverified",
        "sql_analytical_query_count": len(analysis.get("analytical_csv_sha256", {})),
        "chart_count": len(visual.get("charts", {})),
        "executive_report_available": (root / "reports/analysis/executive_findings.pdf").is_file(),
        "artifact_validation_status": "passed" if result.status == "completed" else "failed",
        "remaining_limitations": [] if cold_verified else ["Isolated cold-run performance has not been verified."],
        "failure_type": result.failure_type,
    }


def _report_markdown(summary: dict) -> str:
    lines = ["# Pipeline execution report", "", f"Run: `{summary['pipeline_run_id']}`", f"Status: **{summary['status']}**", f"Duration: {summary['duration_seconds']:.3f} seconds", "", "| Stage | Status | Seconds |", "|---|---|---:|"]
    lines += [f"| {stage['title']} | {stage['status']} | {stage['duration_seconds']:.3f} |" for stage in summary["stages"]]
    lines += ["", f"Source SHA-256: `{summary['source_sha256']}`", f"Processed SHA-256: `{summary['processed_sha256']}`", f"Database load run: `{summary['database_loading_run_id']}`", f"Input records: {summary['input_record_count']}", f"Processed records: {summary['processed_record_count']}", f"Loaded records: {summary['loaded_record_count']}", f"Retention: {summary['retention_percentage']}%", f"Financial reconciliation: {summary['financial_reconciliation_status']}", f"SQL reports: {summary['sql_analytical_query_count']}", f"Charts: {summary['chart_count']}", f"Executive PDF available: {summary['executive_report_available']}", "", *summary["remaining_limitations"]]
    return "\n".join(lines) + "\n"


def _publish(result: PipelineResult, root: Path) -> dict:
    try:
        report = _summary(result, root)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        if result.status=="completed":
            raise
        # A broken input report must not hide the failed stage or its recovery hint.
        report={"pipeline_run_id":result.run_id, "started_at_utc":result.started_at_utc,
                "completed_at_utc":result.completed_at_utc, "duration_seconds":result.duration_seconds,
                "status":result.status,"failure_type":result.failure_type,
                "artifact_validation_status":"failed","stages":[s.as_dict() for s in result.stages]}
    if result.status == "completed":
        directory = root / "reports/pipeline"
        _write_text(directory / "pipeline_execution_report.md", _report_markdown(report))
        _write_json(directory / "pipeline_run_summary.json", report)
    else:
        _write_json(root / "reports/pipeline/failed_runs" / f"{result.run_id}.json", report)
    return report


def _logger(settings: Settings, run_id: str) -> logging.Logger:
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"datarefine.pipeline.{run_id}")
    logger.setLevel(logging.INFO)
    handler = logging.FileHandler(settings.logs_dir / "pipeline.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    return logger


def run(requested_input: str | None = None, *, notify: Callable | None = None,
        cancelled: Callable[[], bool] = lambda: False, run_id: str | None = None) -> dict:
    """Execute stages in dependency order and return a sanitized report."""

    settings = load_settings()
    path = _input_path(settings, requested_input)
    checked(settings.project_root,"logs/pipeline.log")
    checked(settings.project_root,"reports/pipeline/failed_runs")
    result = PipelineResult(uuid.UUID(hex=run_id).hex if run_id else uuid.uuid4().hex, "running", utc_now())
    logger = _logger(settings, result.run_id)
    started = time.monotonic()
    database = None
    try:
        with pipeline_lock(settings.project_root), preserve(settings.project_root) as publication:
            cache=read_cache(settings.project_root)
            cache.setdefault("version",1)
            cache.setdefault("stages",{})
            from datarefine.pipeline_events import history, remember
            try:
                prior=history(settings.project_root)
            except (OSError,ValueError,KeyError,TypeError,RecursionError,AttributeError,OverflowError):
                prior=[]
            stopped=False
            for order, spec in enumerate(STAGES, 1):
                stage = StageResult(spec.key, spec.title, order, started_at_utc=utc_now(), status="running")
                result.stages.append(stage)
                if cancelled():
                    stopped=True
                    stage.status="cancelled"
                    stage.validation="not_checked"
                    if notify:
                        notify(spec.key,stage.status,0,0)
                    for index, later in enumerate(STAGES[order:],order+1):
                        result.stages.append(StageResult(later.key,later.title,index,status="blocked"))
                        if notify:
                            notify(later.key,"blocked",0,0)
                    break
                records=0
                if notify:
                    notify(spec.key,"running",0,0)
                stage_started = time.monotonic()
                if not notify: print(f"[{order:02d}/11] {spec.title}", flush=True)
                logger.info("run=%s stage=%s status=running", result.run_id, spec.key)
                if any(next(s for s in result.stages if s.key == dep).status not in {"completed", "reused"} for dep in spec.dependencies):
                    stage.status = "blocked"
                    stage.validation = "dependency_failed"
                    continue
                try:
                    if spec.key == "environment":
                        issues = [item for item in _checks(settings, False) if item["status"] == "blocked" and item["name"] != "Source dataset"]
                        if issues:
                            raise RuntimeError("Environment prerequisite failed")
                        database = load_database_settings()
                        stage.status = "completed"
                        stage.validation = "passed"
                    elif spec.key == "raw_validation":
                        row_count = validate_csv_file(path, settings.raw_dir, settings.max_input_file_size_bytes)
                        records=row_count
                        source = validate_stage("raw_validation", settings)
                        if row_count != source["combined_record_count"]:
                            raise ValueError("CSV row count differs from recorded source identity")
                        stage.status = "completed"
                        stage.validation = "passed"
                        stage.input_artifacts = {"data/raw/online_retail_ii.csv": source["generated_csv_sha256"]}
                        stage.output_artifacts = {"validated_csv_sha256": source["generated_csv_sha256"]}
                    elif spec.key == "final_verification":
                        for key in ("acquisition", "profiling", "cleaning", "audit", "database_setup", "database_load", "analysis", "visualization"):
                            validated=validate_stage(key, settings, database)
                            if key=="profiling" and "distribution" in cache:
                                distribution(settings.project_root,validated,artifact_hashes(settings.project_root,OUTPUT_PATHS[key]),cache["distribution"])
                        stage.status = "completed"
                        stage.validation = "passed"
                    else:
                        valid, reason, report, outputs = _current(spec.key, settings, cache, database)
                        if valid:
                            stage.status = "reused"
                        else:
                            if spec.key in {"cleaning", "audit"} and (settings.project_root / "reports/quality/database_load_summary.json").is_file():
                                raise RuntimeError("Audited data identity changed; a reviewed database replacement policy is required")
                            if spec.key == "acquisition":
                                _guard_acquisition(settings)
                            if spec.script is None:
                                raise RuntimeError("No stage entry point")
                            if reason!="distribution_required":
                                _run_script(settings.project_root, spec.script)
                            report = validate_stage(spec.key, settings, database)
                            outputs = artifact_hashes(settings.project_root, OUTPUT_PATHS.get(spec.key, ()))
                            stage.status = "completed"
                        stage.validation = "passed"
                        if spec.key=="profiling" and "reports/quality/quality_profile.json" in outputs:
                            from datarefine.profiling_bins import generate
                            if not valid:
                                generate(pipeline=True)
                            info={"generator":generator(settings.project_root)}
                            info["digest"]=distribution(settings.project_root,report,outputs,info)
                            cache["distribution"]=info
                            stage.output_artifacts={**outputs,SUPPLEMENT:info["digest"]}
                        else:
                            stage.output_artifacts=outputs
                        if spec.key=="database_load":
                            records=report.get("loaded_record_count",0)
                        stage.component_run_id = component_run_id(spec.key, report)
                        if spec.key in INPUT_PATHS:
                            stage.input_artifacts = artifact_hashes(settings.project_root, INPUT_PATHS[spec.key])
                        if spec.key in {"acquisition", "raw_validation"}:
                            stage.input_artifacts = {"source_sha256": report.get("original_sha256", "")}
                        if spec.key not in {"acquisition", "database_setup"}:
                            cache["stages"][spec.key] = {"fingerprint": fingerprint(spec.key, settings), "outputs": outputs}
                        logger.info("run=%s stage=%s reuse_reason=%s", result.run_id, spec.key, reason)
                except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - stage boundary sanitizes errors
                    stage.status = "failed"
                    stage.validation = "failed"
                    stage.failure_type = safe_error(exc)
                    result.failure_type = stage.failure_type
                    logger.error("run=%s stage=%s failure=%s", result.run_id, spec.key, stage.failure_type)
                finally:
                    stage.completed_at_utc = utc_now()
                    stage.duration_seconds = round(time.monotonic() - stage_started, 3)
                    if spec.key=="final_verification" and stage.status=="completed" and cancelled():
                        stopped=True
                        stage.status="cancelled"
                    logger.info("run=%s stage=%s status=%s duration=%.3f", result.run_id, spec.key, stage.status, stage.duration_seconds)
                    if notify:
                        notify(spec.key,stage.status,stage.duration_seconds,records)
                    else: print(f"  {stage.status} ({stage.duration_seconds:.3f}s)", flush=True)
                if stage.status == "failed":
                    for remaining_order, remaining in enumerate(STAGES[order:], order + 1):
                        if notify:
                            notify(remaining.key,"blocked",0,0)
                        result.stages.append(StageResult(remaining.key, remaining.title, remaining_order, status="blocked", validation="upstream_failed"))
                    break
            result.status = "cancelled" if stopped else "completed" if all(stage.status in {"completed", "reused"} for stage in result.stages) else "failed"
            result.completed_at_utc = utc_now()
            result.duration_seconds = round(time.monotonic() - started, 3)
            if result.status == "completed":
                write_cache(settings.project_root, cache)
            report = _publish(result, settings.project_root)
            publication["commit"]=result.status=="completed"
            try:
                remember(settings.project_root,report,prior)
            except (OSError,TypeError,KeyError,ValueError):
                logger.warning("History unavailable")
            logger.info("run=%s status=%s duration=%.3f", result.run_id, result.status, result.duration_seconds)
            return report
    finally:
        for handler in logger.handlers[:]:
            handler.close()
            logger.removeHandler(handler)


def plan(requested_input: str | None = None) -> list[dict[str, str]]:
    """Inspect stage artifacts without modifying them."""

    settings = load_settings()
    _input_path(settings, requested_input)
    cache = read_cache(settings.project_root)
    rows = []
    for spec in STAGES:
        if spec.key in {"environment", "raw_validation", "final_verification"}:
            rows.append({"stage": spec.key, "action": "validate", "reason": "always_checked"})
        else:
            valid, reason, _, _ = _current(spec.key, settings, cache, None)
            action = "reuse" if valid else "execute"
            if not valid and spec.key in {"cleaning", "audit"} and (settings.project_root / "reports/quality/database_load_summary.json").is_file():
                action = "blocked"
                reason = "reviewed_database_replacement_required"
            if not valid and spec.key == "acquisition" and (settings.raw_dir / CSV_NAME).exists():
                action = "blocked"
                reason = "existing_source_identity_mismatch"
            rows.append({"stage": spec.key, "action": action, "reason": reason})
    return rows


def status() -> dict:
    """Read current stage identities and the last successful orchestration run."""

    settings = load_settings()
    last = settings.project_root / "reports/pipeline/pipeline_run_summary.json"
    stages = plan()
    return {"last_successful_run": read_json(last).get("pipeline_run_id") if last.is_file() else None,
            "stages": stages, "executive_report_available": (settings.project_root / "reports/analysis/executive_findings.pdf").is_file() and next(row for row in stages if row["stage"] == "visualization")["action"] == "reuse",
            "warnings": [row["stage"] for row in stages if row["action"] in {"execute", "blocked"}]}
