"""Presentation contract for UCI Online Retail II. Never converts values."""

from decimal import Decimal

CURRENCY = "GBP"
SYMBOL = "£"
CURRENCY_NOTE = (
    "Monetary amounts are denominated in pounds sterling (GBP), as specified by "
    "the UCI Online Retail II dataset documentation. Original price values are "
    "preserved without currency conversion. Candidate sales and cancellation "
    "metrics are analytical classifications and should not be interpreted as "
    "audited accounting revenue."
)


def sterling(value: object) -> str:
    """Group and round only the display string, including signed adjustments."""
    amount = Decimal(str(value))
    if not amount.is_finite():
        raise ValueError("Expected a finite amount")
    return f"{'-' if amount < 0 else ''}{SYMBOL}{abs(amount):,.3f}"

