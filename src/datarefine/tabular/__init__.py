"""Dataset capability contracts. The specialized engine stays independent."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    """Route capabilities without assigning business semantics by header."""

    name: str
    formats: tuple[str, ...]
    schema: str
    privacy: str
    storage: str
    analytics: str
    sync: str = "CSV"


RETAIL = Profile(
    "Online Retail II", ("xlsx", "csv"), "fixed", "HMAC", "retail", "GBP retail"
)
GENERIC = Profile(
    "Generic table", ("csv", "xlsx"), "confirmed", "omit", "generation", "descriptive"
)


class Issue(ValueError):
    """Safe, fixed user-facing failure."""


def check(ok: object, message: str = "Invalid dataset configuration") -> None:
    """Keep input and driver diagnostics private."""
    if not ok:
        raise Issue(message)
