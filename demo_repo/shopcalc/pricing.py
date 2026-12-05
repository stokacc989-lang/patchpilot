"""Pricing helpers: discounts and bulk totals.

Money rule for this project: amounts are rounded to cents with
ROUND_HALF_UP (finance requirement). See ticket T1.
"""


def apply_discount(price: float, percent: float) -> float:
    """Return ``price`` reduced by ``percent`` percent, rounded to cents.

    Examples:
        >>> apply_discount(100.0, 10)
        90.0
        >>> apply_discount(10.05, 50)
        5.03
    """
    if price < 0:
        raise ValueError("price must be non-negative")
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    discounted = price * (1 - percent / 100)
    return round(discounted, 2)


def bulk_total(unit_price: float, quantity: int, percent: float) -> float:
    """Total for ``quantity`` units after a bulk discount of ``percent``%."""
    if quantity < 0:
        raise ValueError("quantity must be non-negative")
    return round(apply_discount(unit_price, percent) * quantity, 2)


def with_tax(amount: float, tax_rate: float) -> float:
    """Return ``amount`` plus tax at ``tax_rate`` (e.g. 0.11 for 11%)."""
    if amount < 0:
        raise ValueError("amount must be non-negative")
    return round(amount * (1 + tax_rate), 2)
