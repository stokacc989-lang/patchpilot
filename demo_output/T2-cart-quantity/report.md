# PatchPilot report — T2-cart-quantity

**Ticket:** T2: Cart loses quantity when the same SKU is added twice
**Status:** PATCHED
**SIE backend:** `local-fallback`  |  **Duration:** 49.0s

## Summary

PatchPilot classified this ticket as **bug report**, localized the change to `shopcalc/cart.py` (3 changed lines), and produced a patch that passes the test gate (primary-file tests green, zero new failures, strict improvement): baseline `7 failed, 14 passed in 0.33s` -> final `5 failed, 16 passed in 0.35s`.

## Ticket classification (SIE classify)

| Label | Score |
|---|---|
| bug report | 0.388 **<- chosen** |
| test improvement | 0.144 |
| feature request | 0.101 |
| documentation | 0.098 |
| refactor | 0.090 |
| performance issue | 0.084 |

## Extracted acceptance criteria (SIE extract)

- Adding the same SKU twice accumulates the quantity
- The most recent unit price wins for the whole line
- `remove()` still drops the line when quantity reaches zero
- All tests in `tests/test_cart.py` pass

Named code references extracted from the ticket: `tests/test_cart.py` (file path), `Support` (function name), `add` (function name), `add` (function name), `remove` (function name)

## Code localization (SIE encode -> score)

Retrieval proposes a 20-chunk pool; the cross-encoder reranker decides which chunks (and therefore files) are in scope.

| Chunk | Encode rank (cos) | Rerank rank (score) | In scope |
|---|---|---|---|
| `shopcalc/cart.py::Cart.add` | 0 (0.481) | 0 (76.803) | yes |
| `shopcalc/cart.py::Cart.remove` | 2 (0.295) | 1 (48.266) | yes |
| `shopcalc/pricing.py::apply_discount` | 16 (0.108) | 2 (36.932) | yes |
| `shopcalc/pricing.py::bulk_total` | 5 (0.238) | 3 (34.966) | yes |
| `shopcalc/cart.py::Cart.quantity` | 1 (0.384) | 4 (34.883) | yes |
| `shopcalc/cart.py::Cart.total` | 7 (0.224) | 5 (31.268) | no |
| `shopcalc/cart.py::<module>` | 3 (0.284) | 6 (30.728) | no |
| `shopcalc/reports.py::sales_summary` | 17 (0.083) | 7 (29.806) | no |
| `shopcalc/inventory.py::Inventory.set_stock` | 10 (0.176) | 8 (27.165) | no |
| `shopcalc/shipping.py::<module>` | 15 (0.112) | 9 (26.056) | no |

Files in scope for patching: `shopcalc/cart.py`, `shopcalc/pricing.py`

## Patch and guardrails

- Changed files: `shopcalc/cart.py`
- Changed lines: 3
- Guardrail checks: scope allow-list, no test edits, size budget, secret scan, test gate.
- ticket screening via local-pattern-guard: allowed

## Test evidence

- Before patch: `7 failed, 14 passed in 0.33s`
- After patch: `5 failed, 16 passed in 0.35s`

## Iteration log

- Attempt 1: test gate green — 5 failed, 16 passed in 0.35s

## SIE calls in this run

| Operation | Model | Latency (ms) | Detail |
|---|---|---|---|
| guard | `local-fallback` | 0.1 | safe |
| classify | `local-fallback` | 150.8 | top=bug report |
| extract | `local-fallback` | 0.2 | found=9 |
| encode | `local-fallback` | 33.8 | n=27 |
| encode | `local-fallback` | 0.2 | n=1 |
| score | `local-fallback` | 31.6 | n=20 |

## Patch

```diff
diff --git a/shopcalc/cart.py b/shopcalc/cart.py
index 35eac29..2429cd2 100644
--- a/shopcalc/cart.py
+++ b/shopcalc/cart.py
@@ -18,7 +18,8 @@ class Cart:
             raise ValueError("qty must be positive")
         if unit_price < 0:
             raise ValueError("unit_price must be non-negative")
-        self._items[sku] = (qty, unit_price)
+        current_qty, _ = self._items.get(sku, (0, 0.0))
+        self._items[sku] = (current_qty + qty, unit_price)
 
     def remove(self, sku: str, qty: int = 1) -> None:
         """Remove ``qty`` units of ``sku``; drop the line at zero."""
```

## Notes

- baseline tests: 7 failed, 14 passed in 0.33s
- 5 pre-existing failure(s) remain from unrelated tickets: ['tests/test_inventory.py::test_low_stock_lists_skus_at_or_below_threshold_sorted', 'tests/test_inventory.py::test_low_stock_empty_when_all_above_threshold', 'tests/test_inventory.py::test_low_stock_rejects_negative_threshold', 'tests/test_inventory.py::test_needs_reorder', 'tests/test_pricing.py::test_discount_rounds_half_up']
- localization vs ground truth: gold=['shopcalc/cart.py'] top5_files=['shopcalc/cart.py', 'shopcalc/pricing.py', 'shopcalc/reports.py', 'shopcalc/inventory.py', 'shopcalc/shipping.py'] hit=['shopcalc/cart.py']
