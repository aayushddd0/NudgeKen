"""Recent U.S. Congress stock trades (STOCK Act disclosures) for your stocks.
Data: Bargo Congress Trades API (https://www.bargo.ai/free-apis/congress), free, no key.
Disclosures arrive weeks after the trade, so NudgeKen shows them as context, never as a trigger."""

import json
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import requests

API_URL = "https://www.bargo.ai/free-apis/congress/v1/trades"
CACHE_DIR = Path("data") / "congress_cache"
ATTRIBUTION = "Congress trade data: Bargo (https://www.bargo.ai/free-apis/congress)"


@dataclass
class CongressSummary:
    ticker: str
    buys: int = 0
    sells: int = 0
    members: list[str] = field(default_factory=list)
    latest_disclosure: str = ""
    avg_days_late: float | None = None

    @property
    def count(self) -> int:
        return self.buys + self.sells


def fetch_trades(ticker, days=90, today=None, session=None, cache_dir: Path = CACHE_DIR) -> list[dict]:
    """Trades for one ticker over the last `days` days. Cached per day to respect rate limits."""
    today = today or date.today()
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache = cache_dir / f"{ticker}_{today.isoformat()}.json"
    if cache.exists():
        return json.loads(cache.read_text())

    http = session or requests
    params = {
        "ticker": ticker,
        "from": (today - timedelta(days=days)).isoformat(),
        "to": today.isoformat(),
        "limit": 100,
    }
    response = http.get(API_URL, params=params, timeout=15)
    response.raise_for_status()
    trades = response.json().get("trades", [])
    cache.write_text(json.dumps(trades))
    return trades


def summarize(ticker: str, trades: list[dict]) -> CongressSummary:
    """Count buys and sells, list members, and measure how late trades were disclosed."""
    summary = CongressSummary(ticker)
    delays = []
    for trade in trades:
        kind = str(trade.get("type", "")).lower()
        if kind.startswith("purchase"):
            summary.buys += 1
        elif kind.startswith("sale"):
            summary.sells += 1
        else:
            continue  # exchanges and other types aren't buys or sells

        member = trade.get("member")
        if member and member not in summary.members:
            summary.members.append(member)

        disclosed = trade.get("disclosure_date") or ""
        if disclosed > summary.latest_disclosure:
            summary.latest_disclosure = disclosed
        try:
            traded = date.fromisoformat(trade["transaction_date"])
            delays.append((date.fromisoformat(disclosed) - traded).days)
        except (KeyError, TypeError, ValueError):
            pass  # missing or badly formatted date: skip it for the delay average

    if delays:
        summary.avg_days_late = sum(delays) / len(delays)
    return summary


def congress_for(tickers, days=90, today=None, session=None, cache_dir: Path = CACHE_DIR, pause=0.5):
    """CongressSummary for each ticker. A failure on one ticker doesn't stop the others."""
    results = {}
    for ticker in tickers:
        try:
            results[ticker] = summarize(ticker, fetch_trades(ticker, days, today, session, cache_dir))
        except Exception as error:
            print(f"  (Congress data for {ticker} unavailable: {error})")
        time.sleep(pause)
    return results