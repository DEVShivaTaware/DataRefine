"""Original-row fingerprinting and configurable policy support."""

import hashlib
import json


def source_line_id(source_sha256: str, source_row_number: int) -> str:
    """Derive a stable line ID from source identity and 1-based data-row position."""

    if source_row_number < 1:
        raise ValueError("source_row_number must be positive")
    return hashlib.sha256(
        f"{source_sha256}:{source_row_number}".encode("ascii")
    ).hexdigest()


def exact_row_value(row: list[str]) -> str:
    """Serialize all original source cells unambiguously for exact matching."""

    return json.dumps(row, ensure_ascii=False, separators=(",", ":"))
