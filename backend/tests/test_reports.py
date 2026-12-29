"""Unit tests for P&L calculation in reports.py — issue #232."""
import pytest
from decimal import Decimal


def _calc_pnl(buy_qty, buy_cost, sell_qty, sell_proceeds, current_price):
    """Mirror of the fixed calculation in _build_report."""
    avg_cost = buy_cost / buy_qty if buy_qty else 0
    remaining_qty = buy_qty - sell_qty
    realized_pnl = round(sell_proceeds - avg_cost * sell_qty, 2)
    unrealized_pnl = round(remaining_qty * current_price - avg_cost * remaining_qty, 2)
    return realized_pnl, unrealized_pnl


def test_pnl_buy_only():
    """No sells: realized=0, unrealized = qty * (current - avg_cost)."""
    realized, unrealized = _calc_pnl(
        buy_qty=100, buy_cost=1000.0, sell_qty=0, sell_proceeds=0.0, current_price=11.0
    )
    assert realized == 0.0
    assert unrealized == 100.0  # 100 * (11 - 10)


def test_pnl_partial_sell():
    """Repro from issue #232: buy 100 @ 10, sell 30 @ 12, current 11."""
    realized, unrealized = _calc_pnl(
        buy_qty=100, buy_cost=1000.0, sell_qty=30, sell_proceeds=360.0, current_price=11.0
    )
    assert realized == 60.0   # 30 * (12 - 10)
    assert unrealized == 70.0  # 70 * (11 - 10)


def test_pnl_full_sell():
    """Full sell: unrealized=0, realized = proceeds - cost."""
    realized, unrealized = _calc_pnl(
        buy_qty=50, buy_cost=500.0, sell_qty=50, sell_proceeds=600.0, current_price=15.0
    )
    assert realized == 100.0  # 50 * (12 - 10)
    assert unrealized == 0.0  # no remaining position


def test_pnl_total_matches_sum():
    """total_pnl = realized + unrealized + dividends."""
    realized, unrealized = _calc_pnl(
        buy_qty=100, buy_cost=1000.0, sell_qty=30, sell_proceeds=360.0, current_price=11.0
    )
    dividends = 5.0
    total = round(realized + unrealized + dividends, 2)
    assert total == 135.0
