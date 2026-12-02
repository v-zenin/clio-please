import pytest

from clio.domain.orders import OrderStatus, can_transition
from clio.domain.pricing import total_stars


def test_total():
    assert total_stars(101, 5, 2) == 495


def test_bad_quantity():
    with pytest.raises(ValueError):
        total_stars(100, 0)


def test_order_cannot_skip_payment():
    assert not can_transition(OrderStatus.PENDING_PAYMENT, OrderStatus.FULFILLED)
    assert can_transition(OrderStatus.PENDING_PAYMENT, OrderStatus.PAID)
