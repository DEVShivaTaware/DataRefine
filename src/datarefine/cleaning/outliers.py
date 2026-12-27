"""IQR threshold calculation and non-destructive outlier flags."""

from dataclasses import dataclass


@dataclass(frozen=True)
class IQRBounds:
    """Outlier fences derived from an explicit reference population."""

    q1: float
    q3: float
    multiplier: float
    lower: float
    upper: float


def bounds_from_quartiles(q1: float, q3: float, multiplier: float = 1.5) -> IQRBounds:
    """Calculate Tukey fences from observed quartiles."""

    if q3 < q1 or multiplier <= 0:
        raise ValueError("Invalid IQR parameters")
    spread = q3 - q1
    return IQRBounds(q1, q3, multiplier, q1 - multiplier * spread, q3 + multiplier * spread)


def is_outlier(value: float, bounds: IQRBounds) -> bool:
    """Flag a value outside both fences without changing it."""

    return value < bounds.lower or value > bounds.upper
