from datetime import date

import numpy as np

from nudgeken.optimizer import min_variance_weights
from nudgeken.portfolio import Portfolio
from nudgeken.profile import TraderProfile
from nudgeken.rules import suggested_limits
from nudgeken.suggest import suggest_rebalance

TODAY = date(2026, 12, 23)
PRICES = {"AAPL": 200.0, "MSFT": 100.0}


def make_profile():
    return TraderProfile(
        status="f1_student", style="long_term", risk="low",
        monthly_capital=200, limits=suggested_limits("f1_student"),
    )


def make_portfolio():
    # 1000 cash + 2 AAPL x 200 = 1400 total; AAPL is 28.6%
    return Portfolio(cash=1000.0, holdings={"AAPL": 2.0})


def test_min_variance_known_answer():
    # uncorrelated: weights proportional to 1/variance -> 0.2, 0.8
    w = min_variance_weights(np.diag([0.04, 0.01]))
    assert np.allclose(w, [0.2, 0.8], atol=1e-4)


def test_min_variance_respects_cap():
    w = min_variance_weights(np.diag([0.04, 0.01]), max_weight=0.6)
    assert np.allclose(w, [0.4, 0.6], atol=1e-4)


def test_overweight_stock_gets_sell_suggestion():
    s = suggest_rebalance(make_profile(), make_portfolio(), PRICES, {"AAPL": 0.1, "MSFT": 0.2}, today=TODAY)
    sells = [x for x in s if x.trade.side == "sell"]
    assert sells and sells[0].trade.ticker == "AAPL"


def test_trade_size_capped_by_max_trade_pct():
    s = suggest_rebalance(make_profile(), make_portfolio(), PRICES, {"AAPL": 0.1, "MSFT": 0.2}, today=TODAY)
    assert all(x.trade.amount <= 1400 * 0.05 + 1e-9 for x in s)  # 5% of $1400 = $70


def test_sells_come_before_buys():
    s = suggest_rebalance(make_profile(), make_portfolio(), PRICES, {"AAPL": 0.1, "MSFT": 0.2}, today=TODAY)
    assert [x.trade.side for x in s] == ["sell", "buy"]


def test_small_drift_gives_no_suggestion():
    s = suggest_rebalance(make_profile(), make_portfolio(), PRICES, {"AAPL": 0.28}, today=TODAY)
    assert s == []


def test_risk_rules_still_apply():
    portfolio = make_portfolio()
    portfolio.trade_month, portfolio.trades_this_month = "2026-12", 5  # F-1 cap reached
    s = suggest_rebalance(make_profile(), portfolio, PRICES, {"AAPL": 0.1, "MSFT": 0.2}, today=TODAY)
    assert s and all(not x.allowed for x in s)