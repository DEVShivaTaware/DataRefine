"""Configuration and structured audit records for cleaning."""

from dataclasses import asdict, dataclass, field
from typing import Literal

DuplicatePolicy = Literal["flag", "remove", "error"]


@dataclass(frozen=True)
class CleaningOptions:
    """Explicit, reproducible cleaning policy choices."""

    duplicate_policy: DuplicatePolicy = "flag"
    iqr_multiplier: float = 1.5

    def __post_init__(self) -> None:
        if self.duplicate_policy not in {"flag", "remove", "error"}:
            raise ValueError("Duplicate policy must be flag, remove, or error")
        if not 0 < self.iqr_multiplier < 100:
            raise ValueError("IQR multiplier must be positive and finite")


@dataclass
class OperationAudit:
    """Aggregate outcomes for one cleaning operation."""

    step_name: str
    affected_column: str
    issue_detected: str
    rule_applied: str
    justification: str
    rows_before: int = 0
    rows_after: int = 0
    rows_affected: int = 0
    rows_removed: int = 0
    rows_quarantined: int = 0
    rows_flagged: int = 0
    execution_duration_seconds: float = 0.0
    thresholds: dict[str, float] = field(default_factory=dict)
    detail_counts: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-safe audit record."""

        return asdict(self)
