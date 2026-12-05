# T3: Feature — low-stock alerts for the warehouse dashboard

**Requested by:** Warehouse ops
**Severity:** Medium — new feature

## Problem

The warehouse dashboard needs to flag products that are running low so
the team can reorder before a stockout. The inventory module tracks
stock and reservations but has no way to ask "which SKUs are at or below
a threshold?".

## Acceptance criteria

- [ ] `Inventory.low_stock(threshold)` returns the SKUs whose on-hand
      stock is **at or below** `threshold`, sorted alphabetically
- [ ] `low_stock` returns an empty list when nothing is low
- [ ] `low_stock` raises `ValueError` for a negative threshold
- [ ] `Inventory.needs_reorder(sku, threshold)` returns `True` when the
      SKU's on-hand stock is at or below `threshold` (unknown SKUs count
      as 0 on hand)
- [ ] All tests in `tests/test_inventory.py` pass, including the
      existing reserve/release behaviour

## Notes

Implement the feature in the inventory module. Tests already describe
the expected behaviour; do not change them.
