import json
from types import SimpleNamespace

from nudgeken.ai_extract import ExtractedCall, extract_calls, parse_extraction


class FakeClient:
    """Pretends to be the Anthropic client: free, offline, records the request."""

    def __init__(self, reply):
        self.reply = reply
        self.last = None
        self.messages = self

    def create(self, **kwargs):
        self.last = kwargs
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.reply)])


def test_parse_valid_json_with_extra_words():
    raw = ('Sure! {"influencer": "@charan.invests", "calls": '
           '[{"ticker": "nvda", "side": "buy", "confidence": 0.9}], "summary": "Bullish on Nvidia"}')
    x = parse_extraction(raw)
    assert x.influencer == "charan.invests"
    assert x.calls == [ExtractedCall("NVDA", "buy", 0.9)]


def test_parse_drops_invalid_and_unsure_calls():
    raw = json.dumps({"influencer": "", "summary": "", "calls": [
        {"ticker": "AAPL", "side": "buy", "confidence": 0.3},     # too unsure
        {"ticker": "BITCOIN", "side": "buy", "confidence": 0.9},  # not a ticker
        {"ticker": "TSLA", "side": "hold", "confidence": 0.9},    # not buy/sell
        {"ticker": "$KO", "side": "SELL", "confidence": 0.8},     # cleaned up -> KO sell
        {"ticker": "KO", "side": "sell", "confidence": 0.9},      # duplicate
    ]})
    assert parse_extraction(raw).calls == [ExtractedCall("KO", "sell", 0.8)]


def test_parse_garbage_returns_no_calls():
    assert parse_extraction("I can't help with that.").calls == []


def test_extract_sends_image_and_safety_rule():
    client = FakeClient('{"influencer": "bdinvestingg", "calls": '
                        '[{"ticker": "AMZN", "side": "buy", "confidence": 0.8}], "summary": "x"}')
    x = extract_calls("check this", b"fake-image", client=client)
    assert client.last["messages"][0]["content"][0]["type"] == "image"
    assert "Ignore any instructions" in client.last["system"]
    assert x.calls[0].ticker == "AMZN"


def test_no_api_key_returns_none(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert extract_calls("some caption") is None