"""Exact-money, scale, and denominator regression tests."""

from decimal import Decimal

import pytest

from datarefine.analysis.metrics import bridge_totals
from datarefine.audit import AuditError, percentage, reconcile_finances
from datarefine.cleaning.models import CleaningOptions
from datarefine.cleaning.numeric_validation import (
    line_amount,
    parse_price,
    parse_quantity,
)
from datarefine.database.load_validation import LoadValidationError, _money


def test_negative_zero_and_large_exact_amounts() -> None:
    """Signed arithmetic remains Decimal and does not use float rounding."""

    assert parse_quantity("-2") == -2
    assert parse_quantity("0") == 0
    assert parse_quantity("1.5") is None
    assert parse_price("-0.125") == Decimal("-0.125")
    assert parse_price("NaN") is None
    assert parse_price("Infinity") is None
    assert line_amount(-2, Decimal("1.234")) == Decimal("-2.468")
    assert line_amount(999_999, Decimal("999999999999.999")) == Decimal("999998999999999000.001")
    assert _money("-2.468") == Decimal("-2.468")
    assert _money("0.000") == Decimal("0.000")


@pytest.mark.parametrize("value", ["0.0001", "NaN", "Infinity", "1000000000000000.000", "-1000000000000000.000"])
def test_database_numeric_precision_rejected(value: str) -> None:
    """The loader rejects values PostgreSQL NUMERIC(18,3) cannot preserve."""

    with pytest.raises(LoadValidationError):
        _money(value)


def test_reconciliation_and_percentage_denominator() -> None:
    """Signed components reconcile exactly and undefined percentages stay null."""

    assert reconcile_finances(Decimal("1.500"), Decimal("2.000"), Decimal("-0.500"), Decimal(0)) == 0
    with pytest.raises(AuditError, match="reconcile"):
        reconcile_finances(Decimal("1.501"), Decimal("2.000"), Decimal("-0.500"), Decimal(0))
    assert percentage(0, 0) is None
    assert percentage(1, 4) == "25.00"
    with pytest.raises(AuditError):
        percentage(5, 4)


def test_duplicate_policy_bridge_uses_exact_amounts() -> None:
    """Removing flagged lines changes candidate totals without modifying the source."""

    rows = [
        {"transaction_type": "sale_candidate", "positive_amount": Decimal("10.125"), "negative_amount": Decimal(0), "signed_amount": Decimal("10.125"), "deduplicated_positive_amount": Decimal("8.125"), "deduplicated_negative_amount": Decimal(0), "flagged_duplicate_lines": 1},
        {"transaction_type": "cancellation_candidate", "positive_amount": Decimal(0), "negative_amount": Decimal("-2.005"), "signed_amount": Decimal("-2.005"), "deduplicated_positive_amount": Decimal(0), "deduplicated_negative_amount": Decimal("-2.005"), "flagged_duplicate_lines": 0},
    ]
    bridge = bridge_totals(rows)
    assert bridge["net_candidate_sales"] == "8.120"
    assert bridge["without_flagged_duplicates_net"] == "6.120"
    assert bridge["flagged_duplicate_lines"] == 1


@pytest.mark.parametrize("multiplier", [float("nan"), float("inf"), -1, 0])
def test_invalid_outlier_configuration_rejected(multiplier: float) -> None:
    """Non-finite or nonpositive IQR settings cannot enter cleaning."""

    with pytest.raises(ValueError):
        CleaningOptions(iqr_multiplier=multiplier)
