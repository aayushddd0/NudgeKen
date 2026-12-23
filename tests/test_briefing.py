from types import SimpleNamespace

from nudgeken.briefing import build_context, fallback_briefing, get_briefing
from nudgeken.portfolio import Portfolio, Trade
from nudgeken.profile import TraderProfile
from nudgeken.rules import suggested_limits
from nudgeken.suggest import Suggestion

PRICES = {"AAPL": 200.0, "MSFT": 100.0}
TARGETS = {"AAPL": 0.1, "MSFT": 0.2}


def make_profile():
    return TraderProfile(
        status="f1_student", style="long_term", risk="low",
        monthly_capital=200, limits=suggested_limits("f1_student"),
    )


def make_suggestions():
    return [
        Suggestion(Trade("AAPL", "sell", 0.35, 200.0), "overweight"),
        Suggestion(Trade("MSFT", "buy", 0.7, 100.0), "underweight", ["max_trades_per_month reached"]),
    ]


class FakeClient:
    """Pretends to be the Anthropic client so tests are free and offline."""

    def __init__(self, reply="Sell a little AAPL. This is not financial advice."):
        self.reply = reply
        self.last_request = None
        self.messages = self

    def create(self, **kwargs):
        self.last_request = kwargs
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.reply)])


class BrokenClient:
    messages = None  # calling .create on None raises an error


def test_context_includes_blocked_reason():
    context = build_context(make_profile(), Portfolio(1000, {"AAPL": 2}), PRICES, TARGETS, make_suggestions())
    assert "BLOCKED: max_trades_per_month reached" in context
    assert "International student" in context


def test_ai_briefing_uses_client_reply():
    client = FakeClient()
    text = get_briefing(make_profile(), Portfolio(1000, {"AAPL": 2}), PRICES, TARGETS, make_suggestions(), client)
    assert text.startswith("Sell a little AAPL")
    assert "never invent" in client.last_request["system"]


def test_no_api_key_uses_fallback(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    text = get_briefing(make_profile(), Portfolio(1000, {"AAPL": 2}), PRICES, TARGETS, make_suggestions())
    assert text == fallback_briefing(make_suggestions())


def test_api_error_falls_back_instead_of_crashing():
    text = get_briefing(make_profile(), Portfolio(1000, {"AAPL": 2}), PRICES, TARGETS, make_suggestions(), BrokenClient())
    assert "blocked by your rules" in text