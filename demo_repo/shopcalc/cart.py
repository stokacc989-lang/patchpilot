"""Shopping cart: tracks SKUs, quantities and the running total."""


class Cart:
    """A minimal shopping cart keyed by SKU."""

    def __init__(self) -> None:
        # sku -> (quantity, unit_price)
        self._items: dict[str, tuple[int, float]] = {}

    def add(self, sku: str, qty: int = 1, unit_price: float = 0.0) -> None:
        """Add ``qty`` units of ``sku`` at ``unit_price`` to the cart.

        Adding a SKU that is already in the cart increases its quantity;
        the most recent unit price wins.
        """
        if qty <= 0:
            raise ValueError("qty must be positive")
        if unit_price < 0:
            raise ValueError("unit_price must be non-negative")
        self._items[sku] = (qty, unit_price)

    def remove(self, sku: str, qty: int = 1) -> None:
        """Remove ``qty`` units of ``sku``; drop the line at zero."""
        if sku not in self._items:
            raise KeyError(sku)
        current, price = self._items[sku]
        remaining = current - qty
        if remaining <= 0:
            del self._items[sku]
        else:
            self._items[sku] = (remaining, price)

    def quantity(self, sku: str) -> int:
        """Units of ``sku`` currently in the cart (0 if absent)."""
        return self._items.get(sku, (0, 0.0))[0]

    def total(self) -> float:
        """Cart total in currency units, rounded to cents."""
        return round(sum(qty * price for qty, price in self._items.values()), 2)

    def skus(self) -> list[str]:
        """Sorted list of SKUs present in the cart."""
        return sorted(self._items)
