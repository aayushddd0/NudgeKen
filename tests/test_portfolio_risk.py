from datetime import date

from nudgeken.portfolio import Portfolio, Trade
from nudgeken.profile import TraderProfile
from nudgeken.risk import check_trade
from nudgeken.rules import suggested_limits

TODAY = date(2026, 12, 17)
PRICES = {"AAPL": 200.0, "MSFT": 100.0}


def make_profile(**changes):
    profile = TraderProfile(
        status="f1_student",
        style="long_term",
        risk="low",
        monthly_capital=200,
        limits=suggested_limits("f1_student"),
    )
    for key, value in changes.items():
        setattr(profile, key, value)
    return profile


def make_portfolio(cash=1000.0):
    # total = 1000 cash + 2 AAPL x 200 = 1400
    return Portfolio(cash=cash, holdings={"AAPL": 2.0})


def test_small_buy_is_allowed():
    trade = Trade("MSFT", "buy", 0.5, 100.0)  # $50, under 5% of $1400
    assert check_trade(make_profile(), make_portfolio(), trade, PRICES, TODAY) == []


def test_buy_over_trade_limit_is_blocked():
    trade = Trade("MSFT", "buy", 1, 100.0)  # $100, over 5% of $1400
    problems = check_trade(make_profile(), make_portfolio(), trade, PRICES, TODAY)
    assert any("max_trade_pct" in p for p in problems)


def test_buy_over_position_limit_is_blocked():
    trade = Trade("AAPL", "buy", 0.3, 200.0)  # AAPL would be $460, over 20%
    problems = check_trade(make_profile(), make_portfolio(), trade, PRICES, TODAY)
    assert any("max_position_pct" in p for p in problems)


def test_not_enough_cash_is_blocked():
    trade = Trade("MSFT", "buy", 0.5, 100.0)
    problems = check_trade(make_profile(), make_portfolio(cash=10), trade, PRICES, TODAY)
    assert any("Not enough cash" in p for p in problems)


def test_cannot_sell_more_than_owned():
    trade = Trade("AAPL", "sell", 5, 200.0)
    problems = check_trade(make_profile(), make_portfolio(), trade, PRICES, TODAY)
    assert any("can't sell" in p for p in problems)


def test_blocked_ticker_is_blocked():
    profile = make_profile(blocked_tickers=["MSFT"])
    trade = Trade("MSFT", "buy", 0.5, 100.0)
    problems = check_trade(profile, make_portfolio(), trade, PRICES, TODAY)
    assert any("blocked list" in p for p in problems)


def test_monthly_trade_cap_is_enforced():
    portfolio = make_portfolio()
    portfolio.trade_month, portfolio.trades_this_month = "2026-12", 5
    trade = Trade("MSFT", "buy", 0.5, 100.0)
    problems = check_trade(make_profile(), portfolio, trade, PRICES, TODAY)
    assert any("max_trades_per_month" in p for p in problems)


def test_trade_count_resets_in_new_month():
    portfolio = make_portfolio()
    portfolio.trade_month, portfolio.trades_this_month = "2026-11", 5
    assert portfolio.trades_in_month(TODAY) == 0


def test_apply_trade_updates_cash_and_holdings():
    portfolio = make_portfolio()
    portfolio.apply_trade(Trade("MSFT", "buy", 0.5, 100.0), TODAY)
    assert portfolio.cash == 950
    assert portfolio.holdings["MSFT"] == 0.5
    assert portfolio.trades_in_month(TODAY) == 1


def make_us_profile():
    # $10,000 income x 15% = $1,500 yearly cap
    return make_profile(
        status="us_resident",
        limits=suggested_limits("us_resident", gross_income=10000),
    )


def test_yearly_cap_blocks_buy():
    portfolio = make_portfolio()
    portfolio.history = [
        {"date": "2026-03-01", "ticker": "KO", "side": "buy", "shares": 20, "price": 74.0}
    ]  # $1,480 already invested this year
    trade = Trade("MSFT", "buy", 0.5, 100.0)  # +$50 -> $1,530, over $1,500
    problems = check_trade(make_us_profile(), portfolio, trade, PRICES, TODAY)
    assert any("yearly_invest_cap" in p for p in problems)


def test_last_years_buys_dont_count():
    portfolio = make_portfolio()
    portfolio.history = [
        {"date": "2025-03-01", "ticker": "KO", "side": "buy", "shares": 20, "price": 74.0}
    ]
    trade = Trade("MSFT", "buy", 0.5, 100.0)
    problems = check_trade(make_us_profile(), portfolio, trade, PRICES, TODAY)
    assert not any("yearly_invest_cap" in p for p in problems)


def test_apply_trade_records_history():
    portfolio = make_portfolio()
    portfolio.apply_trade(Trade("MSFT", "buy", 0.5, 100.0), TODAY)
    assert portfolio.history[-1]["date"] == "2026-12-17"
    assert portfolio.bought_this_year(TODAY) == 50