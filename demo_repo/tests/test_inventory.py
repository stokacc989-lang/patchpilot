import pytest

from shopcalc.inventory import Inventory


def test_reserve_and_release():
    inv = Inventory()
    inv.set_stock("SKU-1", 10)
    assert inv.available("SKU-1") == 10
    assert inv.reserve("SKU-1", 4) is True
    assert inv.available("SKU-1") == 6
    assert inv.reserve("SKU-1", 7) is False
    inv.release("SKU-1", 4)
    assert inv.available("SKU-1") == 10


def test_low_stock_lists_skus_at_or_below_threshold_sorted():
    inv = Inventory()
    inv.set_stock("SKU-B", 3)
    inv.set_stock("SKU-A", 5)
    inv.set_stock("SKU-C", 20)
    inv.set_stock("SKU-D", 0)
    assert inv.low_stock(5) == ["SKU-A", "SKU-B", "SKU-D"]
    assert inv.low_stock(0) == ["SKU-D"]


def test_low_stock_empty_when_all_above_threshold():
    inv = Inventory()
    inv.set_stock("SKU-A", 10)
    assert inv.low_stock(5) == []


def test_low_stock_rejects_negative_threshold():
    inv = Inventory()
    with pytest.raises(ValueError):
        inv.low_stock(-1)


def test_needs_reorder():
    inv = Inventory()
    inv.set_stock("SKU-A", 2)
    inv.set_stock("SKU-B", 9)
    assert inv.needs_reorder("SKU-A", 5) is True
    assert inv.needs_reorder("SKU-B", 5) is False
    assert inv.needs_reorder("UNKNOWN", 5) is True  # 0 on hand
