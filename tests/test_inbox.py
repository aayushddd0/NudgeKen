from nudgeken.ai_extract import ExtractedCall, Extraction
from nudgeken.inbox import handle_event
from nudgeken.notify import TelegramBot


class FakeBot:
    def __init__(self):
        self.sent, self.answers = [], []

    def send(self, text, buttons=None):
        self.sent.append((text, buttons))
        return len(self.sent)

    def answer(self, callback_id, text=""):
        self.answers.append(text)

    def download_file(self, file_id):
        return b"image-bytes"


def keys():
    numbers = iter(range(1, 100))
    return lambda: str(next(numbers))


def bullish(text, image):
    return Extraction("", [ExtractedCall("NVDA", "buy", 0.9)], "Bullish on Nvidia")


def test_photo_is_read_and_gets_buttons():
    bot, pending, images = FakeBot(), {}, []

    def extractor(text, image):
        images.append(image)
        return bullish(text, image)

    handle_event(bot, {"kind": "message", "text": "@charan.invests", "photo_id": "f1"}, pending, extractor, None, keys())
    text, buttons = bot.sent[-1]
    assert images == [b"image-bytes"]
    assert "From: charan.invests" in text      # handle taken from the caption
    assert buttons[0][1] == "log:1"


def test_log_tap_calls_on_log():
    bot, pending = FakeBot(), {}
    handle_event(bot, {"kind": "message", "text": "buying $NVDA", "photo_id": None}, pending, bullish, None, keys())
    notes = []
    on_log = lambda x, note: notes.append(note) or "Logged 1 call"
    handle_event(bot, {"kind": "tap", "id": "c1", "data": "log:1"}, pending, bullish, on_log, keys())
    assert notes == ["buying $NVDA"]
    assert bot.sent[-1][0] == "Logged 1 call"
    assert pending == {}


def test_ignore_tap_logs_nothing():
    bot, pending = FakeBot(), {}
    handle_event(bot, {"kind": "message", "text": "x", "photo_id": None}, pending, bullish, None, keys())
    handle_event(bot, {"kind": "tap", "id": "c1", "data": "ignore:1"}, pending, bullish, None, keys())
    assert bot.answers == ["Ignored"]
    assert pending == {}


def test_post_without_calls_gets_no_buttons():
    bot = FakeBot()
    no_calls = lambda text, image: Extraction("someone", [], "Just a holiday post")
    handle_event(bot, {"kind": "message", "text": "Happy holidays!", "photo_id": None}, {}, no_calls, None, keys())
    assert bot.sent[-1][1] is None


def test_extractor_error_is_reported_not_crashed():
    bot = FakeBot()

    def broken(text, image):
        raise RuntimeError("API down")

    handle_event(bot, {"kind": "message", "text": "x", "photo_id": None}, {}, broken, None, keys())
    assert bot.sent[-1][0].startswith("Couldn't read that post")


def test_poll_returns_largest_photo_and_ignores_strangers():
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"ok": True, "result": [
                {"update_id": 1, "message": {"chat": {"id": 111}, "caption": "@x",
                                             "photo": [{"file_id": "small"}, {"file_id": "big"}]}},
                {"update_id": 2, "message": {"chat": {"id": 999}, "text": "hi"}},
                {"update_id": 3, "callback_query": {"id": "t", "data": "log:1",
                                                    "message": {"chat": {"id": 111}}}},
            ]}

    class FakeSession:
        def post(self, url, json=None, timeout=None):
            return FakeResponse()

    bot = TelegramBot("token", chat_id=111, session=FakeSession())
    assert bot.poll() == [
        {"kind": "message", "text": "@x", "photo_id": "big"},
        {"kind": "tap", "id": "t", "data": "log:1"},
    ]