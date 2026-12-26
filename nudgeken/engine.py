"""Run the full analysis in one call: targets, prices, suggestions, optional news and Congress,
plus influencer calls you logged."""

from dataclasses import dataclass, field

from nudgeken.congress import congress_for
from nudgeken.influencers import load_calls, summarize_by_ticker
from nudgeken.market_data import get_latest_prices
from nudgeken.news import news_for
from nudgeken.suggest import compute_targets, suggest_rebalance


@dataclass
class Analysis:
    tickers: list[str]
    targets: dict[str, float]
    prices: dict[str, float]
    suggestions: list
    news: dict = field(default_factory=dict)
    congress: dict = field(default_factory=dict)
    influencers: dict = field(default_factory=dict)


def analyze(profile, portfolio, with_news: bool = False, with_congress: bool = False) -> Analysis:
    tickers = sorted(set(portfolio.holdings) | set(portfolio.watchlist))
    if len(tickers) < 2:
        raise ValueError("Add at least 2 stocks (holdings + watchlist) first.")
    targets = compute_targets(tickers, profile.limits.get("max_position_pct") or 100)
    prices = get_latest_prices(tickers)
    news = news_for(tickers) if with_news else {}
    congress = congress_for(tickers) if with_congress else {}
    influencers = summarize_by_ticker(load_calls())
    suggestions = suggest_rebalance(profile, portfolio, prices, targets)
    return Analysis(tickers, targets, prices, suggestions, news, congress, influencers)