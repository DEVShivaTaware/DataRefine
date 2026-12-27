"""Focused checks of deterministic cleaning rules."""

from decimal import Decimal

import pytest

from datarefine.cleaning.business_rules import classify_transaction
from datarefine.cleaning.date_standardization import parse_invoice_date
from datarefine.cleaning.duplicates import exact_row_value, source_line_id
from datarefine.cleaning.numeric_validation import (
    line_amount,
    parse_price,
    parse_quantity,
)
from datarefine.cleaning.outliers import bounds_from_quartiles, is_outlier
from datarefine.cleaning.privacy import customer_key, load_hmac_key
from datarefine.cleaning.text_standardization import (
    normalize_description,
    normalize_invoice,
    normalize_stock_code,
)


def test_lineage_and_exact_original_duplicates() -> None:
    """Line IDs depend on position, while duplicate identity uses all raw cells."""

    digest = "a" * 64
    assert source_line_id(digest, 1) == source_line_id(digest, 1)
    assert source_line_id(digest, 1) != source_line_id(digest, 2)
    assert exact_row_value(["01", " A "]) != exact_row_value(["01", "A"])


def test_text_dates_and_decimal_precision() -> None:
    """Normalize conservatively and keep exact monetary arithmetic."""

    assert normalize_invoice(" c001 ") == "C001"
    assert normalize_stock_code(" 00123A ") == "00123A"
    assert normalize_description("  Mixed   Case  ") == "Mixed Case"
    assert normalize_description(normalize_description("  Mixed   Case  ")) == "Mixed Case"
    assert parse_invoice_date("2009-12-01 08:00:00") == "2009-12-01 08:00:00"
    assert parse_invoice_date("01/12/2009 08:00") is None
    assert parse_invoice_date("2009-13-01 08:00:00") is None
    assert parse_quantity("-2") == -2
    assert parse_quantity("2.5") is None
    assert parse_quantity("Infinity") is None
    assert parse_price("NaN") is None
    assert line_amount(3, Decimal("0.10")) == Decimal("0.30")
    assert line_amount(10**30, Decimal("0.0000000001")) == Decimal(100000000000000000000)


def test_classification_precedence_and_outliers() -> None:
    """Price and quantity exceptions precede cancellation and sale candidates."""

    assert classify_transaction("C1", -1, Decimal(-1), False) == "negative_price_adjustment"
    assert classify_transaction("C1", 0, Decimal(1), False) == "zero_quantity_event"
    assert classify_transaction("C1", -1, Decimal(0), False) == "zero_price_event"
    assert classify_transaction("C1", -1, Decimal(1), False) == "cancellation_candidate"
    assert classify_transaction("1", -1, Decimal(1), False) == "non_cancellation_negative_quantity"
    assert classify_transaction("1", 1, Decimal(1), True) == "ambiguous_event"
    assert classify_transaction("1", 1, Decimal(1), False) == "sale_candidate"
    bounds = bounds_from_quartiles(1, 10, 1.5)
    assert (bounds.lower, bounds.upper) == (-12.5, 23.5)
    assert is_outlier(24, bounds)
    assert not is_outlier(-12, bounds)


def test_hmac_key_validation_and_determinism(monkeypatch: pytest.MonkeyPatch) -> None:
    """Customer pseudonyms are stable and missing values remain null."""

    monkeypatch.delenv("CUSTOMER_HMAC_KEY", raising=False)
    with pytest.raises(ValueError, match="32 bytes"):
        load_hmac_key()
    monkeypatch.setenv("CUSTOMER_HMAC_KEY", "not-hex")
    with pytest.raises(ValueError, match="valid hex"):
        load_hmac_key()
    key = b"k" * 32
    assert customer_key("00123", key) == customer_key("00123", key)
    assert customer_key("00123", key) != customer_key("123", key)
    assert customer_key("", key) is None
