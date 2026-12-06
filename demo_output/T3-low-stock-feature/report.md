# PatchPilot report — T3-low-stock-feature

**Ticket:** T3: Feature — low-stock alerts for the warehouse dashboard
**Status:** PATCHED
**SIE backend:** `local-fallback`  |  **Duration:** 340.4s

## Summary

PatchPilot classified this ticket as **feature request**, localized the change to `shopcalc/inventory.py` (12 changed lines), and produced a patch that passes the test gate (primary-file tests green, zero new failures, strict improvement): baseline `7 failed, 14 passed in 0.51s` -> final `3 failed, 18 passed in 0.29s`.

## Ticket classification (SIE classify)

| Label | Score |
|---|---|
| feature request | 0.318 **<- chosen** |
| bug report | 0.170 |
| test improvement | 0.123 |
| refactor | 0.110 |
| documentation | 0.082 |
| performance issue | 0.080 |

## Extracted acceptance criteria (SIE extract)

- `Inventory.low_stock(threshold)` returns the SKUs whose on-hand
- `low_stock` returns an empty list when nothing is low
- `low_stock` raises `ValueError` for a negative threshold
- `Inventory.needs_reorder(sku, threshold)` returns `True` when the
- All tests in `tests/test_inventory.py` pass, including the

Named code references extracted from the ticket: `tests/test_inventory.py` (file path), `low_stock` (function name), `needs_reorder` (function name)

## Code localization (SIE encode -> score)

Retrieval proposes a 20-chunk pool; the cross-encoder reranker decides which chunks (and therefore files) are in scope.

| Chunk | Encode rank (cos) | Rerank rank (score) | In scope |
|---|---|---|---|
| `shopcalc/inventory.py::<module>` | 0 (0.431) | 0 (45.114) | yes |
| `shopcalc/inventory.py::Inventory.reserve` | 6 (0.219) | 1 (43.287) | yes |
| `shopcalc/inventory.py::Inventory.set_stock` | 4 (0.300) | 2 (42.693) | yes |
| `shopcalc/inventory.py::Inventory` | 2 (0.315) | 3 (40.140) | yes |
| `shopcalc/inventory.py::Inventory.stock` | 1 (0.374) | 4 (37.833) | yes |
| `shopcalc/cart.py::Cart.add` | 9 (0.163) | 5 (37.830) | no |
| `shopcalc/cart.py::<module>` | 8 (0.205) | 6 (32.352) | no |
| `shopcalc/shipping.py::is_free_shipping` | 3 (0.306) | 7 (30.380) | no |
| `shopcalc/inventory.py::Inventory.available` | 7 (0.216) | 8 (29.908) | no |
| `shopcalc/cart.py::Cart.skus` | 5 (0.226) | 9 (29.629) | no |

Files in scope for patching: `shopcalc/inventory.py`

## Patch and guardrails

- Changed files: `shopcalc/inventory.py`
- Changed lines: 12
- Guardrail checks: scope allow-list, no test edits, size budget, secret scan, test gate.
- ticket screening via local-pattern-guard: allowed

## Test evidence

- Before patch: `7 failed, 14 passed in 0.51s`
- After patch: `3 failed, 18 passed in 0.29s`

## Iteration log

- Attempt 1: test gate green — 3 failed, 18 passed in 0.29s

## SIE calls in this run

| Operation | Model | Latency (ms) | Detail |
|---|---|---|---|
| guard | `local-fallback` | 0.3 | safe |
| classify | `local-fallback` | 1.8 | top=feature request |
| extract | `local-fallback` | 1.0 | found=9 |
| encode | `local-fallback` | 3.4 | n=27 |
| encode | `local-fallback` | 1.6 | n=1 |
| score | `local-fallback` | 12.0 | n=20 |

## Patch

```diff
diff --git a/shopcalc/inventory.py b/shopcalc/inventory.py
index 3cd06b8..8166a9e 100644
--- a/shopcalc/inventory.py
+++ b/shopcalc/inventory.py
@@ -37,3 +37,15 @@ class Inventory:
             raise ValueError("qty must be positive")
         current = self._reserved.get(sku, 0)
         self._reserved[sku] = max(0, current - qty)
+
+    def low_stock(self, threshold: int) -> list[str]:
+        """SKUs whose on-hand stock is at or below threshold, sorted alphabetically."""
+        if threshold < 0:
+            raise ValueError("threshold must be non-negative")
+        return sorted(sku for sku, qty in self._stock.items() if qty <= threshold)
+
+    def needs_reorder(self, sku: str, threshold: int) -> bool:
+        """Return True when the SKU's on-hand stock is at or below threshold."""
+        if threshold < 0:
+            raise ValueError("threshold must be non-negative")
+        return self.stock(sku) <= threshold
```

## Notes

- baseline tests: 7 failed, 14 passed in 0.51s
- 3 pre-existing failure(s) remain from unrelated tickets: ['tests/test_cart.py::test_adding_same_sku_accumulates_quantity', 'tests/test_cart.py::test_adding_same_sku_uses_latest_price', 'tests/test_pricing.py::test_discount_rounds_half_up']
- localization vs ground truth: gold=['shopcalc/inventory.py'] top5_files=['shopcalc/inventory.py', 'shopcalc/cart.py', 'shopcalc/shipping.py', 'shopcalc/reports.py', 'shopcalc/__init__.py'] hit=['shopcalc/inventory.py']
