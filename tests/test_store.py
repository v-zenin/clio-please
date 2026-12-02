from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from clio.infrastructure.store import Store, StoreError


def test_cart_isolation_and_request_idempotency(tmp_path):
    db = Store(tmp_path / "shop.sqlite3")
    db.register(1, "one")
    db.register(2, "two")
    db.change_cart(1, "one", 0, 7, 2)
    db.change_cart(2, "two", 0, 7, 1)
    assert db.cart(1) == (1, {7: 2})
    assert db.cart(2) == (1, {7: 1})
    items = [{"product_id": 7, "quantity": 2, "name": "Demo", "usd": "10.00"}]

    def submit():
        return db.create_request(1, 1, items, Decimal("10"), Decimal("900"))

    with ThreadPoolExecutor(max_workers=2) as executor:
        a, b = list(executor.map(lambda _: submit(), range(2)))
    assert a[0]["id"] == b[0]["id"]
    assert sorted([a[1], b[1]]) == [False, True]
    assert db.cart(1) == (2, {})
    assert db.cart(2) == (1, {7: 1})
    assert len(db.requests(1)) == 1
    assert not db.requests(2)


def test_stale_cart_and_status(tmp_path):
    db = Store(tmp_path / "db.sqlite3")
    db.change_cart(1, "one", 0, 7, 1)
    with pytest.raises(StoreError):
        db.change_cart(1, "one", 0, 7, 2)
    items = [{"product_id": 7, "quantity": 1}]
    db.set("paused", "1", "test")
    with pytest.raises(StoreError):
        db.create_request(1, 1, items, Decimal("5"), Decimal("450"))
    assert db.cart(1)[1] == {7: 1}
    db.set("paused", "0", "test")
    order, _ = db.create_request(1, 1, items, Decimal("5"), Decimal("450"))
    with pytest.raises(StoreError):
        db.set_status(order["id"], "completed", "test")
    db.set_status(order["id"], "accepted", "test")
    db.set_status(order["id"], "completed", "test")
    assert db.get_request(order["id"])["status"] == "completed"
    assert db.audit()
