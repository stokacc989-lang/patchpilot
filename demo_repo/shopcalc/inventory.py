"""Inventory: stock levels and reservations for the warehouse."""


class Inventory:
    """Tracks on-hand stock per SKU and simple reservations."""

    def __init__(self) -> None:
        self._stock: dict[str, int] = {}
        self._reserved: dict[str, int] = {}

    def set_stock(self, sku: str, qty: int) -> None:
        """Set the on-hand quantity for ``sku``."""
        if qty < 0:
            raise ValueError("qty must be non-negative")
        self._stock[sku] = qty

    def stock(self, sku: str) -> int:
        """On-hand quantity for ``sku`` (0 if unknown)."""
        return self._stock.get(sku, 0)

    def available(self, sku: str) -> int:
        """On-hand minus reserved quantity for ``sku``."""
        return self.stock(sku) - self._reserved.get(sku, 0)

    def reserve(self, sku: str, qty: int) -> bool:
        """Reserve ``qty`` units; returns False when stock is insufficient."""
        if qty <= 0:
            raise ValueError("qty must be positive")
        if self.available(sku) < qty:
            return False
        self._reserved[sku] = self._reserved.get(sku, 0) + qty
        return True

    def release(self, sku: str, qty: int) -> None:
        """Release a previous reservation of ``qty`` units."""
        if qty <= 0:
            raise ValueError("qty must be positive")
        current = self._reserved.get(sku, 0)
        self._reserved[sku] = max(0, current - qty)
