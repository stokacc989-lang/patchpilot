"""Shipping cost calculation by parcel weight tiers."""

# (max_weight_kg_inclusive, base_cost)
_TIERS = [
    (1.0, 4.0),
    (3.0, 6.5),
    (5.0, 9.0),
    (10.0, 14.0),
]
_OVERAGE_PER_KG = 1.2


def shipping_cost(weight_kg: float) -> float:
    """Return the shipping cost for a parcel of ``weight_kg`` kilograms."""
    if weight_kg <= 0:
        raise ValueError("weight_kg must be positive")
    for limit, cost in _TIERS:
        if weight_kg <= limit:
            return cost
    base = _TIERS[-1][1]
    extra = weight_kg - _TIERS[-1][0]
    return round(base + extra * _OVERAGE_PER_KG, 2)


def is_free_shipping(order_total: float, threshold: float = 50.0) -> bool:
    """Orders at or above ``threshold`` ship for free."""
    return order_total >= threshold
