"""Influencer calls you log yourself (e.g. from Instagram or Blossom), plus their track record.
There's no public API for these feeds, so NudgeKen records what YOU saw, then measures
whether each influencer's calls actually beat the market (SPY) afterwards."""

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

CALLS_PATH = Path("data") / "influencer_calls.json"
BENCHMARK = "SPY"
CASHTAG = re.compile(r"\$([A-Za-z]{1,5})\b")


@dataclass
class InfluencerCall:
    influencer: str
    ticker: str
    side: str               # "buy" or "sell"
    date: str               # YYYY-MM-DD when you logged it
    price: float            # stock price when logged
    benchmark_price: float  # SPY price when logged
    note: str = ""


@dataclass
class InfluencerSummary:
    ticker: str
    buys: int = 0
    sells: int = 0
    influencers: list[str] = field(default_factory=list)
    latest: str = ""

    @property
    def count(self) -> int:
        return self.buys + self.sells


def load_calls(path: Path = CALLS_PATH) -> list[InfluencerCall]:
    if not path.exists():
        return []
    return [InfluencerCall(**c) for c in json.loads(path.read_text())]


def save_calls(calls: list[InfluencerCall], path: Path = CALLS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(c) for c in calls], indent=2))


def extract_tickers(text: str) -> list[str]:
    """Find cashtags like $NVDA in a pasted caption, in order, without repeats."""
    found = []
    for ticker in CASHTAG.findall(text):
        ticker = ticker.upper()
        if ticker not in found:
            found.append(ticker)
    return found


def summarize_by_ticker(calls, days: int = 60, today: date | None = None) -> dict:
    """Recent calls grouped by ticker."""
    today = today or date.today()
    cutoff = (today - timedelta(days=days)).isoformat()
    summaries = {}
    for call in calls:
        if call.date < cutoff:
            continue
        s = summaries.setdefault(call.ticker, InfluencerSummary(call.ticker))
        if call.side == "buy":
            s.buys += 1
        else:
            s.sells += 1
        if call.influencer not in s.influencers:
            s.influencers.append(call.influencer)
        s.latest = max(s.latest, call.date)
    return summaries


def excess_return(call: InfluencerCall, price_now: float, benchmark_now: float) -> float:
    """How much the call beat SPY since it was logged, in %. A sell call wins if the stock falls."""
    stock = price_now / call.price - 1
    market = benchmark_now / call.benchmark_price - 1
    excess = stock - market
    return (excess if call.side == "buy" else -excess) * 100


def track_record(calls, prices: dict[str, float]) -> list[dict]:
    """Per influencer: number of calls, average return vs SPY, and how often they beat SPY."""
    if BENCHMARK not in prices:
        return []
    results = {}
    for call in calls:
        if call.ticker in prices:
            results.setdefault(call.influencer, []).append(
                excess_return(call, prices[call.ticker], prices[BENCHMARK])
            )
    rows = [
        {
            "influencer": person,
            "calls": len(r),
            "avg_vs_spy_pct": sum(r) / len(r),
            "hit_rate_pct": 100 * sum(x > 0 for x in r) / len(r),
        }
        for person, r in results.items()
    ]
    return sorted(rows, key=lambda row: -row["avg_vs_spy_pct"])


def make_calls(influencer: str, picks, prices: dict[str, float], day: str, note: str = "") -> list:
    """Build InfluencerCall records for (ticker, side) picks that have prices."""
    if BENCHMARK not in prices:
        return []
    return [
        InfluencerCall(influencer, ticker, side, day, prices[ticker], prices[BENCHMARK], note[:200])
        for ticker, side in picks
        if ticker in prices
    ]