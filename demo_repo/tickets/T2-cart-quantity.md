# T2: Cart loses quantity when the same SKU is added twice

**Reported by:** Support (3 customer reports this week)
**Severity:** High — customers are undercharged and stock counts drift

## Problem

If a shopper adds the same product to the cart in two separate actions,
only the second quantity survives. Reproduction:

1. `cart.add("SKU-1", 2, 10.0)`
2. `cart.add("SKU-1", 3, 10.0)`
3. Expected quantity: **5**, total **50.00**. Actual quantity: **3**,
   total **30.00**.

The cart should accumulate quantities for a SKU that is already present.
When the same SKU is added again with a different unit price, the most
recent price should apply to the whole line.

## Acceptance criteria

- [ ] Adding the same SKU twice accumulates the quantity
- [ ] The most recent unit price wins for the whole line
- [ ] `remove()` still drops the line when quantity reaches zero
- [ ] All tests in `tests/test_cart.py` pass

## Notes

Fix the cart implementation. Do not change the tests.
