"""Deterministic customer pseudonyms with a local secret."""

import hashlib
import hmac
import os


def load_hmac_key() -> bytes:
    """Load a 32-byte-or-longer hex secret without exposing its value."""

    raw = os.getenv("CUSTOMER_HMAC_KEY", "")
    try:
        key = bytes.fromhex(raw)
    except ValueError as exc:
        raise ValueError("CUSTOMER_HMAC_KEY must be valid hex") from exc
    if len(key) < 32:
        raise ValueError("CUSTOMER_HMAC_KEY must contain at least 32 bytes")
    return key


def customer_key(customer_id: str, key: bytes) -> str | None:
    """Hash a nonblank identifier identically across all transaction rows."""

    if not customer_id:
        return None
    return hmac.new(key, customer_id.encode("utf-8"), hashlib.sha256).hexdigest()
