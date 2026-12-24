"""Recent news for your stocks, scored with FinBERT.
My news-sentiment research found sentiment does NOT predict next-day returns,
so NudgeKen uses news only as a heads-up for you, never as a reason to trade."""

import os
import re
import time
from dataclasses import dataclass
from datetime import date, timedelta

NEGATIVE_ALERT = -0.3   # average sentiment at or below this triggers a warning
MIN_HEADLINES = 3       # need at least this many headlines before warning
NAME_SUFFIXES = {"inc", "corp", "corporation", "co", "ltd", "plc", "holdings", "group", "company", "the"}


@dataclass
class NewsSummary:
    ticker: str
    count: int
    avg_sentiment: float
    most_negative: str = ""
    most_positive: str = ""

    @property
    def alert(self) -> bool:
        return self.count >= MIN_HEADLINES and self.avg_sentiment <= NEGATIVE_ALERT


def get_news_client():
    """Finnhub client, or None if there's no key in .env."""
    key = os.getenv("FINNHUB_API_KEY")
    if not key:
        return None
    import finnhub

    return finnhub.Client(api_key=key)


def company_keywords(ticker: str, company_name: str = "") -> list[str]:
    """Words a relevant headline should contain, e.g. AMZN + 'Amazon.com Inc' -> ['amzn', 'amazon']."""
    keywords = [ticker.lower()]
    name = re.sub(r"\.com\b", "", company_name.lower())
    tokens = [t for t in re.findall(r"[a-z0-9]+", name) if t not in NAME_SUFFIXES]
    if tokens:
        keywords.append(tokens[0])
    return keywords


def mentions(headline: str, keywords: list[str]) -> bool:
    text = headline.lower()
    return any(re.search(rf"\b{re.escape(k)}\b", text) for k in keywords)


def fetch_recent_headlines(client, ticker: str, days: int = 3, today: date | None = None) -> list[str]:
    """Headlines from the last few days that actually mention the company, without duplicates."""
    today = today or date.today()
    start = today - timedelta(days=days)
    profile = client.company_profile2(symbol=ticker) or {}
    keywords = company_keywords(ticker, profile.get("name", ""))
    articles = client.company_news(ticker, _from=start.isoformat(), to=today.isoformat())
    seen, headlines = set(), []
    for article in articles:
        headline = article.get("headline", "").strip()
        if headline and headline not in seen and mentions(headline, keywords):
            seen.add(headline)
            headlines.append(headline)
    return headlines


def finbert_scorer():
    """Load FinBERT once and return a function that scores a list of headlines (-1 to +1)."""
    from transformers import pipeline

    classifier = pipeline("text-classification", model="ProsusAI/finbert", top_k=None, truncation=True)

    def score(texts: list[str]) -> list[float]:
        scores = []
        for result in classifier(texts):
            probs = {r["label"].lower(): r["score"] for r in result}
            scores.append(probs.get("positive", 0.0) - probs.get("negative", 0.0))
        return scores

    return score


def summarize(ticker: str, headlines: list[str], scorer) -> NewsSummary:
    if not headlines:
        return NewsSummary(ticker, 0, 0.0)
    scores = scorer(headlines)
    ranked = sorted(zip(scores, headlines))
    return NewsSummary(ticker, len(headlines), sum(scores) / len(scores), ranked[0][1], ranked[-1][1])


def news_for(tickers, client=None, scorer=None, days: int = 3, today=None, pause: float = 1.1):
    """NewsSummary for each ticker. Returns {} if there's no Finnhub key."""
    client = client or get_news_client()
    if client is None:
        return {}
    scorer = scorer or finbert_scorer()
    results = {}
    for ticker in tickers:
        try:
            results[ticker] = summarize(ticker, fetch_recent_headlines(client, ticker, days, today), scorer)
        except Exception as error:
            print(f"  (news for {ticker} unavailable: {error})")
        time.sleep(pause)
    return results