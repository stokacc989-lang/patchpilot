import pytest

from shopcalc.pricing import apply_discount, bulk_total, with_tax


def test_discount_basic():
    assert apply_discount(100.0, 10) == 90.0
    assert apply_discount(50.0, 0) == 50.0
    assert apply_discount(50.0, 100) == 0.0


def test_discount_rounds_half_up():
    # 10.05 * 0.5 = 5.025 -> half-up gives 5.03 (banker's rounding gives 5.02)
    assert apply_discount(10.05, 50) == 5.03
    # 2.675-style case: 5.35 * 0.5 = 2.675 -> 2.68
    assert apply_discount(5.35, 50) == 2.68
    # 19.99 * 0.85 = 16.9915 -> 16.99
    assert apply_discount(19.99, 15) == 16.99


def test_discount_rejects_invalid_input():
    with pytest.raises(ValueError):
        apply_discount(-1.0, 10)
    with pytest.raises(ValueError):
        apply_discount(10.0, 101)


def test_bulk_total():
    assert bulk_total(10.05, 4, 50) == 20.12
    assert bulk_total(20.0, 3, 0) == 60.0


def test_with_tax():
    assert with_tax(100.0, 0.11) == 111.0
    assert with_tax(10.05, 0.1) == 11.06  # 11.055 -> half-up 11.06
