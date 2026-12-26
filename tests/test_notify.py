from nudgeken.notify import TelegramBot, process_taps, send_for_approval
from nudgeken.portfolio import Trade
from nudgeken.suggest import Suggestion


def make_suggestions():
    return [
        Suggestion(Trade("AAPL", "sell", 0.35, 200.0), "overweight"),
        Suggestion(Trade("MSFT", "buy", 0.7, 100.0), "underweight", ["max_trades_per_month reached"]),
        Suggestion(Trade("KO", "buy", 1.0, 60.0), "underweight"),
    ]


class FakeBot:
    """Pretends to be Telegram: records what was sent and replays planned taps."""

    def __init__(self, taps=None):
        self.sent, self.edits, self.answers = [], {}, []
        self.taps = list(taps or [])

    def send(self, text, buttons=None):
        self.sent.append((text, buttons))
        return len(self.sent)  # message id

    def edit(self, message_id, text):
        self.edits[message_id] = text

    def answer(self, callback_id, text=""):
        self.answers.append(text)

    def wait_for_taps(self, poll_seconds=25):
        return [self.taps.pop(0)] if self.taps else []


def ticking_clock(times):
    values = iter(times)
    return lambda: next(values)


def test_only_allowed_suggestions_get_buttons():
    bot = FakeBot()
    pending = send_for_approval(bot, make_suggestions(), "briefing text")
    assert sorted(pending) == ["0", "2"]  # MSFT (index 1) is blocked
    assert bot.sent[0][0].startswith("NudgeKen briefing")
    assert bot.sent[1][1][0][1] == "approve:0"


def test_approve_and_skip_taps():
    bot = FakeBot(taps=[("c1", "approve:0"), ("c2", "skip:2")])
    pending = send_for_approval(bot, make_suggestions(), "b")
    approved = []
    process_taps(bot, pending, lambda s: (approved.append(s) or True, "ok"), deadline=10, clock=ticking_clock([0, 1, 2]))
    assert [s.trade.ticker for s in approved] == ["AAPL"]
    assert bot.edits[2].startswith("✅ Done")
    assert bot.edits[3].startswith("❌ Skipped")


def test_blocked_at_tap_time_is_reported():
    bot = FakeBot(taps=[("c1", "approve:0")])
    pending = send_for_approval(bot, make_suggestions(), "b")
    process_taps(bot, pending, lambda s: (False, "Not enough cash"), deadline=10, clock=ticking_clock([0, 1, 11]))
    assert bot.edits[2].startswith("⛔ Blocked")


def test_unanswered_suggestions_expire():
    bot = FakeBot()
    pending = send_for_approval(bot, make_suggestions(), "b")
    process_taps(bot, pending, lambda s: (True, ""), deadline=10, clock=ticking_clock([0, 11]))
    assert bot.edits[2].startswith("⌛ Expired")
    assert bot.edits[3].startswith("⌛ Expired")


def test_taps_from_strangers_are_ignored():
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"ok": True, "result": [
                {"update_id": 1, "callback_query": {"id": "a", "data": "approve:0",
                                                    "message": {"chat": {"id": 111}}}},
                {"update_id": 2, "callback_query": {"id": "b", "data": "approve:0",
                                                    "message": {"chat": {"id": 999}}}},
            ]}

    class FakeSession:
        def post(self, url, json=None, timeout=None):
            return FakeResponse()

    bot = TelegramBot("token", chat_id=111, session=FakeSession())
    assert bot.wait_for_taps() == [("a", "approve:0")]   # chat 999 ignored
    assert bot.offset == 3                                # both marked as seen