"""Focused orchestration tests using an isolated synthetic project root."""

import json
from pathlib import Path

import pytest

from datarefine import pipeline
from datarefine.config import Settings
from datarefine.pipeline_models import STAGES, PipelineResult, StageResult


@pytest.fixture
def fake_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Replace external stage boundaries without touching the real dataset."""

    for name in ("data/raw", "data/processed", "data/rejected", "reports", "logs"):
        (tmp_path / name).mkdir(parents=True)
    settings = Settings(tmp_path, tmp_path / "data/raw", tmp_path / "data/processed", tmp_path / "data/rejected", tmp_path / "reports", tmp_path / "logs", 100_000_000)
    monkeypatch.setattr(pipeline, "load_settings", lambda: settings)
    monkeypatch.setattr(pipeline, "load_database_settings", lambda: object())
    monkeypatch.setattr(pipeline, "validate_csv_file", lambda *_: 4)
    monkeypatch.setattr(pipeline, "validate_stage", lambda *_: {"combined_record_count": 4, "generated_csv_sha256": "abc"})
    monkeypatch.setattr(pipeline, "artifact_hashes", lambda *_: {})
    monkeypatch.setattr(pipeline, "component_run_id", lambda *_: None)
    monkeypatch.setattr(pipeline, "fingerprint", lambda *_: "identity")
    return tmp_path


def test_stage_order_and_dependencies() -> None:
    """The eleven-stage graph must remain topologically ordered."""

    assert len(STAGES) == 11
    seen = set()
    for stage in STAGES:
        assert set(stage.dependencies) <= seen
        seen.add(stage.key)


def test_successful_reuse(fake_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A valid warm run reuses downstream artifacts without executing scripts."""

    monkeypatch.setattr(pipeline, "_checks", lambda *_: [{"name": "test", "status": "passed"}])
    monkeypatch.setattr(pipeline, "_current", lambda key, *_: (True, "cache_valid", {}, {}))
    monkeypatch.setattr(pipeline, "_publish", lambda result, root: {"status": result.status, "stages": [stage.as_dict() for stage in result.stages]})
    report = pipeline.run()
    assert report["status"] == "completed"
    assert len(report["stages"]) == 11
    assert report["stages"][4]["status"] == "reused"
    assert report["stages"][-1]["status"] == "completed"


def test_failed_stage_blocks_dependents(fake_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A script failure stops later stages and records only sanitized information."""

    monkeypatch.setattr(pipeline, "_checks", lambda *_: [{"name": "test", "status": "passed"}])
    monkeypatch.setattr(pipeline, "_current", lambda key, *_: (False, "stale", {}, {}) if key == "profiling" else (True, "valid", {}, {}))
    monkeypatch.setattr(pipeline, "_publish", lambda result, root: {"status": result.status, "stages": [stage.as_dict() for stage in result.stages]})

    def fail(*_args: object) -> None:
        raise ValueError("secret=do-not-print")

    monkeypatch.setattr(pipeline, "_run_script", fail)
    report = pipeline.run()
    assert report["status"] == "failed"
    assert report["stages"][3]["failure_type"] == "ValueError"
    assert all(stage["status"] == "blocked" for stage in report["stages"][4:])
    assert "do-not-print" not in json.dumps(report)
    assert "do-not-print" not in (fake_project / "logs/pipeline.log").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "target",
    ["environment", "acquisition", "raw_validation", "cleaning", "audit",
     "database_setup", "database_load", "analysis", "visualization",
     "final_verification"],
)
def test_each_stage_failure_blocks_downstream_and_sanitizes(
    fake_project: Path, monkeypatch: pytest.MonkeyPatch, target: str,
) -> None:
    """Synthetic boundary failures never produce a successful downstream run."""

    monkeypatch.setattr(pipeline, "_current", lambda key, *_: (
        (False, "stale", {}, {}) if key == target else (True, "valid", {}, {})
    ))
    if target == "environment":
        monkeypatch.setattr(pipeline, "_checks", lambda *_: [
            {"name": "Synthetic prerequisite", "status": "blocked"},
        ])
    else:
        monkeypatch.setattr(pipeline, "_checks", lambda *_: [])

    def fail(*_args: object) -> None:
        raise ValueError("secret=synthetic-sensitive-value")

    if target == "raw_validation":
        monkeypatch.setattr(pipeline, "validate_csv_file", fail)
    elif target == "final_verification":
        monkeypatch.setattr(
            pipeline, "validate_stage",
            lambda key, *_: (
                {"combined_record_count": 4, "generated_csv_sha256": "abc"}
                if key == "raw_validation" else fail()
            ),
        )
    else:
        monkeypatch.setattr(pipeline, "_run_script", fail)
    report = pipeline.run()
    stages = report["stages"]
    index = next(i for i, stage in enumerate(stages) if stage["key"] == target)
    assert report["status"] == "failed"
    assert stages[index]["status"] == "failed"
    assert all(stage["status"] == "blocked" for stage in stages[index + 1:])
    assert "synthetic-sensitive-value" not in json.dumps(report)
    assert "synthetic-sensitive-value" not in (
        fake_project / "logs/pipeline.log"
    ).read_text(encoding="utf-8")
    with pipeline.pipeline_lock(fake_project):
        pass


def test_interrupt_is_recorded(fake_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An interrupted stage releases the lock and blocks later stages."""

    monkeypatch.setattr(pipeline, "_checks", lambda *_: [{"name": "test", "status": "passed"}])
    monkeypatch.setattr(pipeline, "_current", lambda key, *_: (False, "stale", {}, {}) if key == "profiling" else (True, "valid", {}, {}))
    monkeypatch.setattr(pipeline, "_publish", lambda result, root: {"status": result.status, "stages": [stage.as_dict() for stage in result.stages]})
    monkeypatch.setattr(pipeline, "_run_script", lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    report = pipeline.run()
    assert report["stages"][3]["failure_type"] == "KeyboardInterrupt"
    with pipeline.pipeline_lock(fake_project):
        pass


def test_lock_rejects_concurrent_run(tmp_path: Path) -> None:
    """The OS lock rejects a second holder and works again after release."""

    with pipeline.pipeline_lock(tmp_path), pytest.raises(RuntimeError, match="execution lock"), pipeline.pipeline_lock(tmp_path):
        pass
    with pipeline.pipeline_lock(tmp_path):
        pass


def test_invalid_input_is_rejected(fake_project: Path) -> None:
    """An explicit path outside the approved raw CSV is refused."""

    with pytest.raises(ValueError, match="traversal"):
        pipeline._input_path(pipeline.load_settings(), "../outside.csv")


def test_existing_source_guard(fake_project: Path) -> None:
    """A present CSV with invalid metadata is never overwritten."""

    (fake_project / "data/raw/online_retail_ii.csv").write_text("bad", encoding="utf-8")
    with pytest.raises(ValueError, match="refusing overwrite"):
        pipeline._guard_acquisition(pipeline.load_settings())


def test_plan_blocks_stale_cleaning(fake_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A loaded database prevents automatic replacement after data identity drift."""

    (fake_project / "reports/quality").mkdir()
    (fake_project / "reports/quality/database_load_summary.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(pipeline, "_current", lambda key, *_: (False, "identity_changed", {}, {}) if key == "cleaning" else (True, "valid", {}, {}))
    stage = next(item for item in pipeline.plan() if item["stage"] == "cleaning")
    assert stage["action"] == "blocked"


@pytest.mark.parametrize("cached_fingerprint,cached_outputs", [("old", {}), ("current", {"report": "old"})])
def test_cache_rejects_changed_identity(fake_project: Path, monkeypatch: pytest.MonkeyPatch, cached_fingerprint: str, cached_outputs: dict[str, str]) -> None:
    """Changed configuration/code identity or output hashes prevent reuse."""

    monkeypatch.setattr(pipeline, "validate_stage", lambda *_: {})
    monkeypatch.setattr(pipeline, "artifact_hashes", lambda *_: {"report": "current"})
    monkeypatch.setattr(pipeline, "fingerprint", lambda *_: "current")
    cache = {"stages": {"analysis": {"fingerprint": cached_fingerprint, "outputs": cached_outputs}}}
    valid, reason, _, _ = pipeline._current("analysis", pipeline.load_settings(), cache, None)
    assert not valid
    assert reason == "identity_changed"


def test_doctor_distinguishes_dependency_docker_and_database_failures(fake_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Independent prerequisite failures are visible without changing resources."""

    monkeypatch.setattr(pipeline, "_requirements", lambda *_: (_ for _ in ()).throw(ValueError()))
    monkeypatch.setattr(pipeline, "find_docker", lambda: (_ for _ in ()).throw(FileNotFoundError()))
    monkeypatch.setattr(pipeline, "verify_docker", lambda *_: (_ for _ in ()).throw(FileNotFoundError()))
    monkeypatch.setattr(pipeline, "validate_stage", lambda *_: (_ for _ in ()).throw(ConnectionError()))
    checks = {item["name"]: item["status"] for item in pipeline._checks(pipeline.load_settings(), True)}
    assert checks["Dependencies"] == "blocked"
    assert checks["Docker CLI"] == "blocked"
    assert checks["PostgreSQL and roles"] == "warning"


def test_failed_publication_preserves_previous_success(fake_project: Path) -> None:
    """A failed run gets a separate record and leaves the last success untouched."""

    report_dir = fake_project / "reports/pipeline"
    report_dir.mkdir(parents=True)
    previous = report_dir / "pipeline_run_summary.json"
    previous.write_text('{"pipeline_run_id":"prior"}', encoding="utf-8")
    result = PipelineResult("failed-example", "failed", "start", "end", 1.0, [StageResult("audit", "Audit", 6, status="failed")], "ValueError")
    report = pipeline._publish(result, fake_project)
    assert report["status"] == "failed"
    assert json.loads(previous.read_text(encoding="utf-8"))["pipeline_run_id"] == "prior"
    assert (report_dir / "failed_runs/failed-example.json").is_file()


def test_success_report_contains_stage_and_reconciliation(fake_project: Path) -> None:
    """A successful publication creates aggregate JSON and a readable report."""

    result = PipelineResult("ok-example", "completed", "start", "end", 2.5, [StageResult("environment", "Environment", 1, status="completed")])
    pipeline._publish(result, fake_project)
    report_dir = fake_project / "reports/pipeline"
    assert json.loads((report_dir / "pipeline_run_summary.json").read_text(encoding="utf-8"))["stages"][0]["status"] == "completed"
    assert "Source SHA-256" in (report_dir / "pipeline_execution_report.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("stop_at", ["before", "raw_validation", "database_load", "final_verification"])
def test_cooperative_boundary(fake_project: Path, monkeypatch: pytest.MonkeyPatch, stop_at: str) -> None:
    """An active stage drains before downstream work is refused."""
    monkeypatch.setattr(pipeline, "_checks", lambda *_: [])
    monkeypatch.setattr(pipeline, "_current", lambda *_: (True, "cache_valid", {}, {}))
    events = []
    requested = stop_at == "before"

    def observe(key: str, state: str, seconds: float, rows: int) -> None:
        nonlocal requested
        events.append((key, state, rows))
        if key == stop_at and state == "running":
            requested = True

    report = pipeline.run(notify=observe, cancelled=lambda: requested)
    assert report["status"] == "cancelled"
    assert sum(s["status"] == "cancelled" for s in report["stages"]) == 1
    assert not (fake_project / "reports/pipeline/pipeline_run_summary.json").exists()
    if stop_at == "database_load":
        assert ("database_load", "reused", 0) in events
        assert ("analysis", "cancelled", 0) in events
    if stop_at == "before":
        assert all(state != "running" for _, state, _ in events)
    else:
        assert ("raw_validation", "completed", 4) in events
    with pipeline.pipeline_lock(fake_project):
        pass


def test_defer_cancel_through_staging_and_cleanup(fake_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Stage cleanup finishes before observing a pending cooperative cancellation."""
    monkeypatch.setattr(pipeline, "_checks", lambda *_: [])
    monkeypatch.setattr(pipeline, "_current", lambda key, *_: (key != "database_load", "check", {}, {}))
    events = []

    def stage(_root: Path, script: str) -> None:
        assert script == "load_database.py"
        events.append("staging")
        events.append("request")
        events.append("cleanup")

    def cancellation() -> bool:
        if "request" in events:
            events.append("ack")
            return True
        return False

    monkeypatch.setattr(pipeline, "_run_script", stage)
    report = pipeline.run(cancelled=cancellation)
    assert events == ["staging", "request", "cleanup", "ack"]
    assert report["status"] == "cancelled"
    assert report["stages"][7]["status"] == "completed"
    assert report["stages"][8]["status"] == "cancelled"


def test_failure_survives_corrupt_metadata(fake_project: Path) -> None:
    """Retain actionable stage information without reading damaged reports into events."""
    directory = fake_project / "reports/quality"
    directory.mkdir()
    (directory / "dataset_metadata.json").write_bytes(b"{")
    result = PipelineResult("x", "failed", "start", "end", 1.0, [StageResult("acquisition", "Source", 2, status="failed")])
    assert pipeline._publish(result, fake_project)["stages"][0]["status"] == "failed"
