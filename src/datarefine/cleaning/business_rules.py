"""Conservative, deterministic candidate classifications."""

from decimal import Decimal


def classify_transaction(
    invoice: str,
    quantity: int,
    price: Decimal,
    administrative_candidate: bool,
) -> str:
    """Apply precedence while keeping independent signal flags elsewhere."""

    if price < 0:
        return "negative_price_adjustment"
    if quantity == 0:
        return "zero_quantity_event"
    if price == 0:
        return "zero_price_event"
    if invoice.startswith("C") and quantity < 0:
        return "cancellation_candidate"
    if invoice.startswith("C"):
        return "ambiguous_event"
    if quantity < 0:
        return "non_cancellation_negative_quantity"
    if administrative_candidate:
        return "ambiguous_event"
    return "sale_candidate"
