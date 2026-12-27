"""Exact parsing of quantities and monetary values."""

from decimal import Decimal, InvalidOperation, localcontext


def parse_quantity(value: str) -> int | None:
    """Accept only finite integral values."""

    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    if not number.is_finite() or number != number.to_integral_value():
        return None
    return int(number)


def parse_price(value: str) -> Decimal | None:
    """Accept a finite price without rounding or binary-float conversion."""

    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def line_amount(quantity: int, price: Decimal) -> Decimal:
    """Return an exact signed line amount."""

    with localcontext() as context:
        context.prec = max(28, len(str(abs(quantity))) + len(price.as_tuple().digits) + 2)
        return Decimal(quantity) * price
