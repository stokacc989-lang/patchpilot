import pytest

from shopcalc.cart import Cart


def test_add_and_total():
    cart = Cart()
    cart.add("SKU-1", 2, 10.0)
    cart.add("SKU-2", 1, 5.5)
    assert cart.quantity("SKU-1") == 2
    assert cart.total() == 25.5
    assert cart.skus() == ["SKU-1", "SKU-2"]


def test_adding_same_sku_accumulates_quantity():
    cart = Cart()
    cart.add("SKU-1", 2, 10.0)
    cart.add("SKU-1", 3, 10.0)
    assert cart.quantity("SKU-1") == 5
    assert cart.total() == 50.0


def test_adding_same_sku_uses_latest_price():
    cart = Cart()
    cart.add("SKU-1", 2, 10.0)
    cart.add("SKU-1", 1, 12.0)
    assert cart.quantity("SKU-1") == 3
    assert cart.total() == 36.0


def test_remove_partial_and_full():
    cart = Cart()
    cart.add("SKU-1", 3, 10.0)
    cart.remove("SKU-1", 1)
    assert cart.quantity("SKU-1") == 2
    cart.remove("SKU-1", 2)
    assert cart.quantity("SKU-1") == 0
    assert cart.skus() == []


def test_remove_missing_sku_raises():
    cart = Cart()
    with pytest.raises(KeyError):
        cart.remove("NOPE")


def test_add_rejects_non_positive_qty():
    cart = Cart()
    with pytest.raises(ValueError):
        cart.add("SKU-1", 0, 10.0)
