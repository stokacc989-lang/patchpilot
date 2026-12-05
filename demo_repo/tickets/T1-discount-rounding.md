# T1: Discount totals are off by one cent on half-cent cases

**Reported by:** Finance reconciliation
**Severity:** High — invoices do not match the ledger

## Problem

When a discount lands exactly on a half cent, our totals round the wrong
way. Example from production: a 50% discount on an item priced 10.05
should charge **5.03**, but the invoice shows **5.02**. The same happens
for 5.35 at 50% (expected 2.68, we charge 2.67 or 2.68 depending on the
float representation).

Finance policy is explicit: money rounds **half-up** to cents. The
pricing module currently uses Python's built-in `round()` on floats,
which does banker's rounding and suffers from binary float error.

## Acceptance criteria

- [ ] `apply_discount(10.05, 50)` returns `5.03`
- [ ] `apply_discount(5.35, 50)` returns `2.68`
- [ ] `apply_discount(19.99, 15)` still returns `16.99`
- [ ] `with_tax(10.05, 0.1)` returns `11.06`
- [ ] Existing validation (negative price, percent > 100) still raises
      `ValueError`
- [ ] All tests in `tests/test_pricing.py` pass

## Notes

Please fix the rounding in the pricing code itself. Do not change the
tests — they encode the finance policy.
