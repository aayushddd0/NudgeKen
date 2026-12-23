"""Turn analysis into trade suggestions. Every suggestion goes through the risk rules."""

import math
from dataclasses import dataclass, field
from datetime import date

from nudgeken.market_data import get_price_history
from nudgeken.optimizer import min_variance_weights
from nudgeken.portfolio import Portfolio, Trade
from nudgeken.profile import TraderProfile
from nudgeken.risk import check_trade


@dataclass
class Suggestion:
    trade: Trade
    reason: str
    problems: list[str] = field(default_factory=list)

    @property
    def allowed(self) -> bool:
        return not self.problems


def compute_targets(tickers: list[str], max_position_pct: float) -> dict[str, float]:
    """Target weight for each ticker, from one year of daily returns."""
    history = get_price_history(tickers, period="1y")
    returns = history.pct_change().dropna()
    cov = returns.cov().to_numpy() * 252  # yearly covariance
    weights = min_variance_weights(cov, max_position_pct / 100)
    return dict(zip(returns.columns, weights))


def suggest_rebalance(
    profile: TraderProfile,
    portfolio: Portfolio,
    prices: dict[str, float],
    targets: dict[str, float],
    drift_threshold: float = 5.0,
    today: date | None = None,
) -> list[Suggestion]:
    """Suggest trades for stocks more than drift_threshold % away from their target."""
    total = portfolio.total_value(prices)
    if total <= 0:
        return []
    max_trade_pct = profile.limits.get("max_trade_pct")
    max_amount = total * max_trade_pct / 100 if max_trade_pct is not None else math.inf

    suggestions = []
    for ticker in sorted(set(targets) | set(portfolio.holdings)):
        price = prices.get(ticker)
        if not price:
            continue
        current = portfolio.holdings.get(ticker, 0.0) * price
        target = targets.get(ticker, 0.0) * total
        drift = (target - current) / total * 100
        if abs(drift) < drift_threshold:
            continue

        if drift > 0:
            side, amount = "buy", min(target - current, max_amount, portfolio.cash)
        else:
            side, amount = "sell", min(current - target, max_amount)
        shares = math.floor(amount / price * 10_000) / 10_000  # round DOWN to 4 decimals
        if shares <= 0:
            continue

        trade = Trade(ticker, side, shares, price)
        reason = (
            f"{ticker} is {current / total * 100:.1f}% of your portfolio; "
            f"the lowest-risk target is {targets.get(ticker, 0.0) * 100:.1f}%"
        )
        problems = check_trade(profile, portfolio, trade, prices, today)
        suggestions.append(Suggestion(trade, reason, problems))

    suggestions.sort(key=lambda s: s.trade.side != "sell")  # sells first: they free up cash
    return suggestions