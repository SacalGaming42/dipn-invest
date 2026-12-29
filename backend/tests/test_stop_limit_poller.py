"""Unit tests for the paper stop-limit poller trigger logic (#330 follow-up)."""
from decimal import Decimal

from app.services.stop_limit_poller import _should_fill


class _FakeOrder:
    def __init__(self, order_type: str, stop_price, price):
        self.order_type = order_type
        self.stop_price = stop_price
        self.price = price


def test_buy_fills_between_stop_and_limit():
    order = _FakeOrder("buy", stop_price=Decimal("100"), price=Decimal("105"))
    assert not _should_fill(order, 99.0)      # not triggered yet
    assert _should_fill(order, 100.0)         # triggered at stop, within limit
    assert _should_fill(order, 104.5)
    assert not _should_fill(order, 106.0)     # gapped past limit — rests


def test_sell_fills_between_limit_and_stop():
    order = _FakeOrder("sell", stop_price=Decimal("90"), price=Decimal("85"))
    assert not _should_fill(order, 95.0)      # above stop — not triggered
    assert _should_fill(order, 90.0)          # triggered, above limit
    assert _should_fill(order, 87.0)
    assert not _should_fill(order, 80.0)      # gapped below limit — rests


def test_no_limit_price_fills_on_trigger():
    buy = _FakeOrder("buy", stop_price=Decimal("100"), price=None)
    assert _should_fill(buy, 101.0)
    assert not _should_fill(buy, 99.0)
    sell = _FakeOrder("sell", stop_price=Decimal("90"), price=None)
    assert _should_fill(sell, 89.0)
    assert not _should_fill(sell, 91.0)
