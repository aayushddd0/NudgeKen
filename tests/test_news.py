from datetime import date

from nudgeken.briefing import build_context
from nudgeken.news import company_keywords, fetch_recent_headlines, news_for, summarize
from nudgeken.portfolio import Portfolio
from nudgeken.profile import TraderProfile
from nudgeken.rules import suggested_limits


class FakeFinnhub:
    """Pretends to be Finnhub: offline, instant, no key."""

    def company_profile2(self, symbol):
        return {"name": "Amazon.com Inc"}

    def company_news(self, ticker, _from, to):
        return [
            {"headline": "Amazon shares slide after weak forecast"},
            {"headline": "Amazon shares slide after weak forecast"},  # duplicate
            {"headline": "Netflix stock is down 25%"},                # not about Amazon
            {"headline": "AWS outage hits Amazon customers"},
        ]


def fake_scorer(texts):
    return [-0.8 for _ in texts]  # pretend everything is very negative


def test_company_keywords_from_official_name():
    assert company_keywords("AMZN", "Amazon.com Inc") == ["amzn", "amazon"]


def test_fetch_keeps_relevant_unique_headlines():
    headlines = fetch_recent_headlines(FakeFinnhub(), "AMZN", today=date(2026, 12, 24))
    assert headlines == ["Amazon shares slide after weak forecast", "AWS outage hits Amazon customers"]


def test_alert_needs_enough_negative_headlines():
    assert not summarize("AMZN", ["a", "b"], fake_scorer).alert      # only 2 headlines
    assert summarize("AMZN", ["a", "b", "c"], fake_scorer).alert     # 3 negative headlines


def test_news_for_without_key_returns_empty(monkeypatch):
    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    assert news_for(["AMZN"]) == {}


def test_news_for_with_fake_client():
    news = news_for(["AMZN"], client=FakeFinnhub(), scorer=fake_scorer, pause=0)
    assert news["AMZN"].count == 2
    assert news["AMZN"].avg_sentiment == -0.8


def test_briefing_context_includes_news():
    profile = TraderProfile(
        status="f1_student", style="long_term", risk="low",
        monthly_capital=200, limits=suggested_limits("f1_student"),
    )
    news = news_for(["AMZN"], client=FakeFinnhub(), scorer=fake_scorer, pause=0)
    context = build_context(profile, Portfolio(1000), {}, {}, [], news)
    assert "AMZN: 2 headlines" in context
    assert "does not predict next-day returns" in context