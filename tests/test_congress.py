from datetime import date

from nudgeken.briefing import build_context
from nudgeken.congress import congress_for, fetch_trades, summarize
from nudgeken.portfolio import Portfolio
from nudgeken.profile import TraderProfile
from nudgeken.rules import suggested_limits

TODAY = date(2026, 12, 24)
SAMPLE = [
    {"member": "Hon. Jane Doe", "type": "purchase", "transaction_date": "2026-11-01", "disclosure_date": "2026-11-21"},
    {"member": "Hon. Jane Doe", "type": "purchase", "transaction_date": "2026-11-10", "disclosure_date": "2026-12-10"},
    {"member": "Hon. John Roe", "type": "sale_partial", "transaction_date": "2026-11-15", "disclosure_date": "2026-11-25"},
    {"member": "Hon. John Roe", "type": "exchange", "transaction_date": "2026-11-15", "disclosure_date": "2026-11-25"},
]


class FakeResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {"trades": SAMPLE, "page": 0, "limit": 100, "count": len(SAMPLE)}


class FakeSession:
    """Pretends to be `requests`, so tests never hit the internet."""

    def __init__(self):
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        return FakeResponse()


def test_summarize_counts_buys_and_sells():
    s = summarize("NVDA", SAMPLE)
    assert (s.buys, s.sells) == (2, 1)                 # "exchange" is ignored
    assert s.members == ["Hon. Jane Doe", "Hon. John Roe"]


def test_summarize_measures_disclosure_delay():
    s = summarize("NVDA", SAMPLE)
    assert s.latest_disclosure == "2026-12-10"
    assert s.avg_days_late == (20 + 30 + 10) / 3


def test_cache_avoids_second_api_call(tmp_path):
    session = FakeSession()
    fetch_trades("NVDA", today=TODAY, session=session, cache_dir=tmp_path)
    fetch_trades("NVDA", today=TODAY, session=session, cache_dir=tmp_path)
    assert session.calls == 1


def test_one_failing_ticker_does_not_stop_others(tmp_path):
    class Flaky(FakeSession):
        def get(self, url, params=None, timeout=None):
            if params["ticker"] == "BAD":
                raise ConnectionError("down")
            return super().get(url, params, timeout)

    results = congress_for(["BAD", "NVDA"], today=TODAY, session=Flaky(), cache_dir=tmp_path, pause=0)
    assert list(results) == ["NVDA"]


def test_briefing_context_includes_congress(tmp_path):
    profile = TraderProfile(
        status="f1_student", style="long_term", risk="low",
        monthly_capital=200, limits=suggested_limits("f1_student"),
    )
    congress = congress_for(["NVDA"], today=TODAY, session=FakeSession(), cache_dir=tmp_path, pause=0)
    context = build_context(profile, Portfolio(1000), {}, {}, [], congress=congress)
    assert "NVDA: 2 buys, 1 sales by 2 member(s)" in context
    assert "disclosed about 20 days after trading" in context