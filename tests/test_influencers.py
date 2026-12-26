import pytest
from datetime import date

from nudgeken.briefing import build_context
from nudgeken.influencers import (
    InfluencerCall,
    excess_return,
    extract_tickers,
    load_calls,
    save_calls,
    summarize_by_ticker,
    track_record,
)
from nudgeken.portfolio import Portfolio
from nudgeken.profile import TraderProfile
from nudgeken.rules import suggested_limits

TODAY = date(2026, 12, 25)


def call(person="charan.invests", ticker="NVDA", side="buy", day="2026-12-01", price=100.0, spy=500.0):
    return InfluencerCall(person, ticker, side, day, price, spy)


def test_extract_cashtags_from_caption():
    caption = "Loading up on $nvda and $AMZN this week, $NVDA again! Up $100 today"
    assert extract_tickers(caption) == ["NVDA", "AMZN"]


def test_summary_only_counts_recent_calls():
    calls = [call(), call(side="sell", person="bdinvestingg"), call(day="2026-06-01")]
    s = summarize_by_ticker(calls, today=TODAY)["NVDA"]
    assert (s.buys, s.sells) == (1, 1)  # the June call is older than 60 days
    assert s.influencers == ["charan.invests", "bdinvestingg"]


def test_excess_return_vs_spy():
    # stock +10%, SPY +1% -> beat the market by 9 points
    assert round(excess_return(call(), 110.0, 505.0), 6) == 9.0
    assert round(excess_return(call(side="sell"), 110.0, 505.0), 6) == -9.0


def test_track_record_ranks_and_hit_rate():
    calls = [
        call(person="A", ticker="NVDA"),
        call(person="A", ticker="KO"),
        call(person="B", ticker="NVDA", side="sell"),
    ]
    prices = {"NVDA": 110.0, "KO": 90.0, "SPY": 500.0}
    rows = track_record(calls, prices)
    assert rows[0]["influencer"] == "A"          # A: +10 and -10 -> average 0
    assert rows[0]["hit_rate_pct"] == 50
    assert rows[1]["avg_vs_spy_pct"] == pytest.approx(-10)  # B called sell, stock rose 10%

def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "calls.json"
    save_calls([call()], path)
    assert load_calls(path) == [call()]


def test_briefing_marks_influencers_unverified():
    profile = TraderProfile(
        status="f1_student", style="long_term", risk="low",
        monthly_capital=200, limits=suggested_limits("f1_student"),
    )
    influencers = summarize_by_ticker([call()], today=TODAY)
    context = build_context(profile, Portfolio(1000), {}, {}, [], influencers=influencers)
    assert "unverified opinions" in context
    assert "NVDA: 1 buy, 0 sell calls by charan.invests" in context