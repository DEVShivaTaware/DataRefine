"""Explicit parsing of timezone-naive invoice timestamps."""

import re
from datetime import datetime

SUPPORTED_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f")
ISO_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d{1,6})?")


def parse_invoice_date(value: str) -> str | None:
    """Return an ISO timestamp or None for an unsupported/ambiguous value."""

    if not ISO_TIMESTAMP.fullmatch(value):
        return None
    for format_string in SUPPORTED_FORMATS:
        try:
            return datetime.strptime(value, format_string).isoformat(sep=" ")
        except ValueError:
            continue
    return None
