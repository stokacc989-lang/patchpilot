# PatchPilot report — T1-discount-rounding

**Ticket:** T1: Discount totals are off by one cent on half-cent cases
**Status:** PATCHED
**SIE backend:** `local-fallback`  |  **Duration:** 240.7s

## Summary

PatchPilot classified this ticket as **bug report**, localized the change to `shopcalc/cart.py, shopcalc/pricing.py` (24 changed lines), and produced a patch that passes the test gate (primary-file tests green, zero new failures, strict improvement): baseline `7 failed, 14 passed in 0.18s` -> final `6 failed, 15 passed in 0.59s`.

## Ticket classification (SIE classify)

| Label | Score |
|---|---|
| bug report | 0.172 **<- chosen** |
| test improvement | 0.104 |
| performance issue | 0.103 |
| feature request | 0.081 |
| documentation | 0.072 |
| refactor | 0.071 |

## Extracted acceptance criteria (SIE extract)

- `apply_discount(10.05, 50)` returns `5.03`
- `apply_discount(5.35, 50)` returns `2.68`
- `apply_discount(19.99, 15)` still returns `16.99`
- `with_tax(10.05, 0.1)` returns `11.06`
- Existing validation (negative price, percent > 100) still raises
- All tests in `tests/test_pricing.py` pass

Named code references extracted from the ticket: `tests/test_pricing.py` (file path), `round` (function name), `apply_discount` (function name), `apply_discount` (function name), `apply_discount` (function name), `with_tax` (function name), `validation` (function name)

## Code localization (SIE encode -> score)

Retrieval proposes a 20-chunk pool; the cross-encoder reranker decides which chunks (and therefore files) are in scope.

| Chunk | Encode rank (cos) | Rerank rank (score) | In scope |
|---|---|---|---|
| `shopcalc/pricing.py::apply_discount` | 0 (0.488) | 0 (90.431) | yes |
| `shopcalc/pricing.py::<module>` | 2 (0.241) | 1 (62.255) | yes |
| `shopcalc/pricing.py::bulk_total` | 1 (0.257) | 2 (51.614) | yes |
| `shopcalc/pricing.py::with_tax` | 4 (0.153) | 3 (49.549) | yes |
| `shopcalc/cart.py::Cart.add` | 5 (0.122) | 4 (35.864) | yes |
| `shopcalc/shipping.py::shipping_cost` | 18 (0.060) | 5 (29.646) | no |
| `shopcalc/shipping.py::<module>` | 3 (0.178) | 6 (29.504) | no |
| `shopcalc/cart.py::Cart.total` | 6 (0.103) | 7 (29.127) | no |
| `shopcalc/reports.py::sales_summary` | 13 (0.073) | 8 (28.231) | no |
| `shopcalc/shipping.py::is_free_shipping` | 14 (0.064) | 9 (25.450) | no |

Files in scope for patching: `shopcalc/pricing.py`, `shopcalc/cart.py`

## Patch and guardrails

- Changed files: `shopcalc/cart.py`, `shopcalc/pricing.py`
- Changed lines: 24
- Guardrail checks: scope allow-list, no test edits, size budget, secret scan, test gate.
- ticket screening via local-pattern-guard: allowed

## Test evidence

- Before patch: `7 failed, 14 passed in 0.18s`
- After patch: `6 failed, 15 passed in 0.59s`

## Iteration log

- Attempt 1: test gate green — 6 failed, 15 passed in 0.59s

## SIE calls in this run

| Operation | Model | Latency (ms) | Detail |
|---|---|---|---|
| guard | `local-fallback` | 0.8 | safe |
| classify | `local-fallback` | 65.7 | top=bug report |
| extract | `local-fallback` | 0.7 | found=14 |
| encode | `local-fallback` | 59.2 | n=27 |
| encode | `local-fallback` | 0.2 | n=1 |
| score | `local-fallback` | 80.9 | n=20 |

## Patch

```diff
diff --git a/shopcalc/cart.py b/shopcalc/cart.py
index 35eac29..6ac0c40 100644
--- a/shopcalc/cart.py
+++ b/shopcalc/cart.py
@@ -1,5 +1,7 @@
 """Shopping cart: tracks SKUs, quantities and the running total."""
 
+from decimal import Decimal, ROUND_HALF_UP
+
 
 class Cart:
     """A minimal shopping cart keyed by SKU."""
@@ -37,7 +39,10 @@ class Cart:
 
     def total(self) -> float:
         """Cart total in currency units, rounded to cents."""
-        return round(sum(qty * price for qty, price in self._items.values()), 2)
+        if not self._items:
+            return 0.0
+        total_val = sum(Decimal(str(qty)) * Decimal(str(price)) for qty, price in self._items.values())
+        return float(total_val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
 
     def skus(self) -> list[str]:
         """Sorted list of SKUs present in the cart."""
diff --git a/shopcalc/pricing.py b/shopcalc/pricing.py
index d3136d3..dd7bdad 100644
--- a/shopcalc/pricing.py
+++ b/shopcalc/pricing.py
@@ -4,6 +4,8 @@ Money rule for this project: amounts are rounded to cents with
 ROUND_HALF_UP (finance requirement). See ticket T1.
 """
 
+from decimal import Decimal, ROUND_HALF_UP
+
 
 def apply_discount(price: float, percent: float) -> float:
     """Return ``price`` reduced by ``percent`` percent, rounded to cents.
@@ -18,19 +20,26 @@ def apply_discount(price: float, percent: float) -> float:
         raise ValueError("price must be non-negative")
     if not 0 <= percent <= 100:
         raise ValueError("percent must be between 0 and 100")
-    discounted = price * (1 - percent / 100)
-    return round(discounted, 2)
+    d_price = Decimal(str(price))
+    d_percent = Decimal(str(percent))
+    discounted = d_price * (Decimal("1") - d_percent / Decimal("100"))
+    return float(discounted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
 
 
 def bulk_total(unit_price: float, quantity: int, percent: float) -> float:
     """Total for ``quantity`` units after a bulk discount of ``percent``%."""
     if quantity < 0:
         raise ValueError("quantity must be non-negative")
-    return round(apply_discount(unit_price, percent) * quantity, 2)
+    d_discounted = Decimal(str(apply_discount(unit_price, percent)))
+    d_total = d_discounted * Decimal(str(quantity))
+    return float(d_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
 
 
 def with_tax(amount: float, tax_rate: float) -> float:
     """Return ``amount`` plus tax at ``tax_rate`` (e.g. 0.11 for 11%)."""
     if amount < 0:
         raise ValueError("amount must be non-negative")
-    return round(amount * (1 + tax_rate), 2)
+    d_amount = Decimal(str(amount))
+    d_tax = Decimal(str(tax_rate))
+    total_val = d_amount * (Decimal("1") + d_tax)
+    return float(total_val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
```

## Notes

- baseline tests: 7 failed, 14 passed in 0.18s
- 6 pre-existing failure(s) remain from unrelated tickets: ['tests/test_cart.py::test_adding_same_sku_accumulates_quantity', 'tests/test_cart.py::test_adding_same_sku_uses_latest_price', 'tests/test_inventory.py::test_low_stock_lists_skus_at_or_below_threshold_sorted', 'tests/test_inventory.py::test_low_stock_empty_when_all_above_threshold', 'tests/test_inventory.py::test_low_stock_rejects_negative_threshold', 'tests/test_inventory.py::test_needs_reorder']
- localization vs ground truth: gold=['shopcalc/pricing.py'] top5_files=['shopcalc/pricing.py', 'shopcalc/cart.py', 'shopcalc/shipping.py', 'shopcalc/reports.py', 'shopcalc/inventory.py'] hit=['shopcalc/pricing.py']
