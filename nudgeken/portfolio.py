"""Portfolio tracking for paper trading (no real money)."""

import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

PORTFOLIO_PATH = Path("data/portfolio.json")


@dataclass
class Trade:
    ticker: str
    side: str      # "buy" or "sell"
    shares: float
    price: float

    @property
    def amount(self) -> float:
        return self.shares * self.price


@dataclass
class Portfolio:
    cash: float
    holdings: dict[str, float] = field(default_factory=dict)  # ticker -> shares
    trade_month: str = ""        # e.g. "2026-12"
    trades_this_month: int = 0

    def total_value(self, prices: dict[str, float]) -> float:
        stock_value = sum(
            shares * prices.get(ticker, 0.0) for ticker, shares in self.holdings.items()
        )
        return self.cash + stock_value

    def weights(self, prices: dict[str, float]) -> dict[str, float]:
        """Percent of the total portfolio in each stock."""
        total = self.total_value(prices)
        if total == 0:
            return {}
        return {
            ticker: shares * prices.get(ticker, 0.0) / total * 100
            for ticker, shares in self.holdings.items()
        }

    def trades_in_month(self, today: date | None = None) -> int:
        """Trades made this calendar month. The count resets each new month."""
        month = (today or date.today()).strftime("%Y-%m")
        return self.trades_this_month if self.trade_month == month else 0

    def apply_trade(self, trade: Trade, today: date | None = None) -> None:
        """Update cash, holdings and the monthly trade count."""
        ticker = trade.ticker.upper()
        if trade.side == "buy":
            self.cash -= trade.amount
            self.holdings[ticker] = self.holdings.get(ticker, 0.0) + trade.shares
        else:
            self.cash += trade.amount
            self.holdings[ticker] -= trade.shares
            if self.holdings[ticker] <= 1e-9:
                del self.holdings[ticker]
        self.trades_this_month = self.trades_in_month(today) + 1
        self.trade_month = (today or date.today()).strftime("%Y-%m")


def save_portfolio(portfolio: Portfolio, path: Path = PORTFOLIO_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(portfolio), indent=2))


def load_portfolio(path: Path = PORTFOLIO_PATH) -> Portfolio | None:
    if not path.exists():
        return None
    return Portfolio(**json.loads(path.read_text()))