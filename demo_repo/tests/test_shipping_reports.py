import pytest

from shopcalc.reports import format_money, sales_summary
from shopcalc.shipping import is_free_shipping, shipping_cost


def test_shipping_tiers():
    assert shipping_cost(0.5) == 4.0
    assert shipping_cost(2.0) == 6.5
    assert shipping_cost(5.0) == 9.0
    assert shipping_cost(10.0) == 14.0
    assert shipping_cost(12.0) == 16.4


def test_shipping_rejects_non_positive_weight():
    with pytest.raises(ValueError):
        shipping_cost(0)


def test_free_shipping_threshold():
    assert is_free_shipping(50.0) is True
    assert is_free_shipping(49.99) is False


def test_format_money():
    assert format_money(1234.5) == "USD 1,234.50"


def test_sales_summary():
    text = sales_summary([("SKU-1", 2, 20.0), ("SKU-2", 1, 5.5)])
    assert "TOTAL" in text
    assert "USD 25.50" in text
    assert sales_summary([]) == "No sales."
