"""Conservative, stock-code-based description recovery."""

import csv
from collections import defaultdict
from pathlib import Path

from datarefine.cleaning.text_standardization import (
    is_administrative_candidate,
    is_placeholder,
    normalize_description,
    normalize_stock_code,
)


def reliable_description_map(csv_path: Path) -> dict[str, str]:
    """Keep only product-like codes with one normalized non-placeholder name."""

    observed: dict[str, set[str]] = defaultdict(set)
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            stock = normalize_stock_code(row["StockCode"])
            description = normalize_description(row["Description"])
            if stock and description and not is_placeholder(description):
                observed[stock].add(description)
    return {
        stock: next(iter(descriptions))
        for stock, descriptions in observed.items()
        if len(descriptions) == 1 and not is_administrative_candidate(stock)
    }


def recover_description(
    stock_code: str, description: str, mapping: dict[str, str]
) -> tuple[str, bool]:
    """Recover a blank description only from an unambiguous product mapping."""

    if description:
        return description, False
    candidate = mapping.get(stock_code)
    return (candidate, True) if candidate is not None else ("", False)
