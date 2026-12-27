"""Conservative, idempotent normalization of retail text fields."""

import re

PLACEHOLDERS = frozenset({"?", "-", "na", "n/a", "none", "null", "unknown", "missing", "tbd"})
PRODUCT_CODE = re.compile(r"\d{5}[A-Za-z]?")


def normalize_invoice(value: str) -> str:
    """Trim an invoice and normalize only its leading cancellation marker."""

    result = value.strip()
    return "C" + result[1:] if result[:1] == "c" else result


def normalize_stock_code(value: str) -> str:
    """Preserve identifier characters and leading zeros while trimming edges."""

    return value.strip()


def normalize_description(value: str) -> str:
    """Collapse whitespace without changing case or meaningful symbols."""

    return re.sub(r"\s+", " ", value.strip())


def normalize_country(value: str) -> str:
    """Trim country names without speculative name mappings."""

    return value.strip()


def is_placeholder(value: str) -> bool:
    """Identify suspicious placeholder text without deleting it."""

    return value.strip().casefold() in PLACEHOLDERS


def is_administrative_candidate(stock_code: str) -> bool:
    """Flag nonstandard codes as review candidates, never as proven fees."""

    return not bool(PRODUCT_CODE.fullmatch(stock_code))
