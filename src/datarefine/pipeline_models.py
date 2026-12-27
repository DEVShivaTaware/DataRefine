"""Typed records for the single-command DataRefine pipeline."""

from dataclasses import asdict, dataclass, field
from typing import Literal

StageStatus = Literal["pending", "running", "completed", "reused", "skipped", "cancelled", "failed", "blocked"]


@dataclass(frozen=True)
class StageSpec:
    """A stage with explicit upstream dependencies and optional standalone script."""

    key: str
    title: str
    dependencies: tuple[str, ...] = ()
    script: str | None = None


@dataclass
class StageResult:
    """Sanitized, aggregate-only execution metadata for one stage."""

    key: str
    title: str
    order: int
    status: StageStatus = "pending"
    started_at_utc: str | None = None
    completed_at_utc: str | None = None
    duration_seconds: float = 0.0
    input_artifacts: dict[str, str] = field(default_factory=dict)
    output_artifacts: dict[str, str] = field(default_factory=dict)
    component_run_id: str | None = None
    validation: str = "not_checked"
    failure_type: str | None = None

    def as_dict(self) -> dict:
        """Serialize without local paths, credentials, or row-level content."""

        return asdict(self)


@dataclass
class PipelineResult:
    """One orchestration run and its ordered stage outcomes."""

    run_id: str
    status: str
    started_at_utc: str
    completed_at_utc: str | None = None
    duration_seconds: float = 0.0
    stages: list[StageResult] = field(default_factory=list)
    failure_type: str | None = None


STAGES = (
    StageSpec("environment", "Environment validation"),
    StageSpec("acquisition", "Dataset acquisition and conversion", ("environment",), "acquire_dataset.py"),
    StageSpec("raw_validation", "Raw dataset validation", ("acquisition",)),
    StageSpec("profiling", "Raw data profiling", ("raw_validation",), "profile_dataset.py"),
    StageSpec("cleaning", "Data cleaning", ("profiling",), "clean_dataset.py"),
    StageSpec("audit", "Independent cleaning audit", ("cleaning",), "audit_dataset.py"),
    StageSpec("database_setup", "PostgreSQL infrastructure", ("environment",), "setup_database.py"),
    StageSpec("database_load", "Transactional database loading", ("audit", "database_setup"), "load_database.py"),
    StageSpec("analysis", "SQL business analytics", ("database_load",), "run_analysis.py"),
    StageSpec("visualization", "Visualization and executive reporting", ("analysis",), "generate_visualizations.py"),
    StageSpec("final_verification", "Final artifact verification", ("raw_validation", "audit", "database_load", "analysis", "visualization")),
)
