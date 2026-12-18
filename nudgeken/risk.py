"""Risk checks: every trade must pass these before it can happen."""

from datetime import date

from nudgeken.portfolio import Portfolio, Trade
from nudgeken.profile import TraderProfile


def check_trade(
    profile: TraderProfile,
    portfolio: Portfolio,
    trade: Trade,
    prices: dict[str, float],
    today: date | None = None,
) -> list[str]:
    """Return a list of problems. An empty list means the trade is allowed."""
    problems = []
    limits = profile.limits
    ticker = trade.ticker.upper()
    total = portfolio.total_value(prices)

    if trade.side not in ("buy", "sell"):
        return [f"Invalid side: {trade.side}"]
    if trade.shares <= 0:
        return ["Shares must be more than 0"]

    if ticker in profile.blocked_tickers:
        problems.append(f"{ticker} is on your blocked list (employer restriction)")

    cap = limits.get("max_trades_per_month")
    if cap is not None and portfolio.trades_in_month(today) >= cap:
        problems.append(f"max_trades_per_month reached ({cap} trades this month)")

    if trade.side == "buy":
        if trade.amount > portfolio.cash:
            problems.append(
                f"Not enough cash: need ${trade.amount:,.2f}, have ${portfolio.cash:,.2f}"
            )

        max_trade = limits.get("max_trade_pct")
        if max_trade is not None and trade.amount > total * max_trade / 100:
            problems.append(
                f"max_trade_pct: ${trade.amount:,.2f} is over {max_trade}% "
                f"of your ${total:,.2f} portfolio"
            )

        max_position = limits.get("max_position_pct")
        if max_position is not None:
            current = portfolio.holdings.get(ticker, 0.0) * trade.price
            if current + trade.amount > total * max_position / 100:
                problems.append(
                    f"max_position_pct: {ticker} would be over {max_position}% of your portfolio"
                )

        yearly_cap = limits.get("yearly_invest_cap")
        if yearly_cap is not None:
            spent = portfolio.bought_this_year(today)
            if spent + trade.amount > yearly_cap:
                problems.append(
                    f"yearly_invest_cap: ${spent:,.2f} already invested this year, "
                    f"this trade would pass your ${yearly_cap:,.2f} cap"
                )
    else:
        owned = portfolio.holdings.get(ticker, 0.0)
        if trade.shares > owned:
            problems.append(f"You own {owned} shares of {ticker}, can't sell {trade.shares}")

    return problems