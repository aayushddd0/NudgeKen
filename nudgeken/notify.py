"""Send trade suggestions to your phone via Telegram, with Approve / Skip buttons.
Talks to the Telegram Bot HTTP API directly and polls for taps, so no server is needed.
Run `python -m nudgeken.notify` once to find your chat ID."""

import os
import time

import requests

API = "https://api.telegram.org/bot{token}/{method}"
APPROVAL_MINUTES = 30


class TelegramBot:
    def __init__(self, token: str, chat_id, session=None):
        self.token = token
        self.chat_id = str(chat_id)
        self.http = session or requests
        self.offset = 0  # tells Telegram which updates we've already seen

    @classmethod
    def from_env(cls):
        token = os.getenv("TELEGRAM_BOT_TOKEN")
        chat_id = os.getenv("TELEGRAM_CHAT_ID")
        if not token or not chat_id:
            return None
        return cls(token, chat_id)

    def call(self, method: str, **params):
        response = self.http.post(API.format(token=self.token, method=method), json=params, timeout=40)
        response.raise_for_status()
        data = response.json()
        if not data.get("ok"):
            raise RuntimeError(data.get("description", "Telegram error"))
        return data["result"]

    def send(self, text: str, buttons=None) -> int:
        params = {"chat_id": self.chat_id, "text": text}
        if buttons:
            params["reply_markup"] = {
                "inline_keyboard": [[{"text": label, "callback_data": data} for label, data in buttons]]
            }
        return self.call("sendMessage", **params)["message_id"]

    def edit(self, message_id: int, text: str) -> None:
        self.call("editMessageText", chat_id=self.chat_id, message_id=message_id, text=text)

    def answer(self, callback_id: str, text: str = "") -> None:
        self.call("answerCallbackQuery", callback_query_id=callback_id, text=text)

    def wait_for_taps(self, poll_seconds: int = 25):
        """Wait up to poll_seconds for button taps. Returns (callback_id, data) from YOUR chat only."""
        updates = self.call(
            "getUpdates", offset=self.offset, timeout=poll_seconds, allowed_updates=["callback_query"]
        )
        taps = []
        for update in updates:
            self.offset = update["update_id"] + 1
            query = update.get("callback_query")
            if not query:
                continue
            if str(query["message"]["chat"]["id"]) != self.chat_id:
                continue  # someone else found the bot: ignore them
            taps.append((query["id"], query.get("data", "")))
        return taps
    def poll(self, poll_seconds: int = 25):
        """Messages and button taps from YOUR chat. Each event is a dict with a 'kind' key."""
        updates = self.call(
            "getUpdates", offset=self.offset, timeout=poll_seconds,
            allowed_updates=["message", "callback_query"],
        )
        events = []
        for update in updates:
            self.offset = update["update_id"] + 1
            if "callback_query" in update:
                query = update["callback_query"]
                if str(query["message"]["chat"]["id"]) == self.chat_id:
                    events.append({"kind": "tap", "id": query["id"], "data": query.get("data", "")})
            elif "message" in update:
                msg = update["message"]
                if str(msg["chat"]["id"]) != self.chat_id:
                    continue  # strangers are ignored
                photo = msg.get("photo")
                events.append({
                    "kind": "message",
                    "text": msg.get("text") or msg.get("caption") or "",
                    "photo_id": photo[-1]["file_id"] if photo else None,  # last = largest size
                })
        return events

    def download_file(self, file_id: str) -> bytes:
        info = self.call("getFile", file_id=file_id)
        response = self.http.get(
            f"https://api.telegram.org/file/bot{self.token}/{info['file_path']}", timeout=30
        )
        response.raise_for_status()
        return response.content


def describe(s) -> str:
    t = s.trade
    return f"{t.side.upper()} {t.shares} {t.ticker} (~${t.amount:,.2f})"


def format_suggestion(s, news=None, congress=None, influencers=None) -> str:
    lines = [describe(s), f"Why: {s.reason}"]
    n = (news or {}).get(s.trade.ticker)
    if n and n.count:
        lines.append(f"News: {n.count} headlines, sentiment {n.avg_sentiment:+.2f}")
        if n.alert and s.trade.side == "buy":
            lines.append("WARNING: recent news is strongly negative. Review before approving.")
    c = (congress or {}).get(s.trade.ticker)
    if c and c.count:
        lines.append(f"Congress (90 days): {c.buys} buys, {c.sells} sales")
    i = (influencers or {}).get(s.trade.ticker)
    if i and i.count:
        lines.append(f"Influencers (your log): {i.buys} buy, {i.sells} sell calls by {', '.join(i.influencers)}")
    return "\n".join(lines)


def send_for_approval(bot, suggestions, briefing: str, news=None, congress=None, influencers=None) -> dict:
    """Send the briefing, then one message with buttons per allowed suggestion."""
    bot.send(f"NudgeKen briefing\n\n{briefing}")
    pending = {}
    for i, s in enumerate(suggestions):
        if not s.allowed:
            continue
        key = str(i)
        message_id = bot.send(
            format_suggestion(s, news, congress, influencers),
            buttons=[("✅ Approve", f"approve:{key}"), ("❌ Skip", f"skip:{key}")],
        )
        pending[key] = (s, message_id)
    return pending


def send_for_approval(bot, suggestions, briefing: str, news=None, congress=None) -> dict:
    """Send the briefing, then one message with buttons per allowed suggestion."""
    bot.send(f"NudgeKen briefing\n\n{briefing}")
    pending = {}
    for i, s in enumerate(suggestions):
        if not s.allowed:
            continue
        key = str(i)
        message_id = bot.send(
            format_suggestion(s, news, congress),
            buttons=[("✅ Approve", f"approve:{key}"), ("❌ Skip", f"skip:{key}")],
        )
        pending[key] = (s, message_id)
    return pending


def process_taps(bot, pending: dict, on_approve, deadline: float, clock=time.time) -> None:
    """Handle taps until every suggestion is answered or the deadline passes."""
    while pending and clock() < deadline:
        for callback_id, data in bot.wait_for_taps():
            action, _, key = data.partition(":")
            if key not in pending:
                bot.answer(callback_id, "Already handled or expired")
                continue
            s, message_id = pending.pop(key)
            if action == "approve":
                ok, note = on_approve(s)
                bot.answer(callback_id, "Done" if ok else "Blocked")
                bot.edit(message_id, f"{'✅ Done' if ok else '⛔ Blocked'}: {describe(s)}\n{note}")
            else:
                bot.answer(callback_id, "Skipped")
                bot.edit(message_id, f"❌ Skipped: {describe(s)}")
    for s, message_id in pending.values():
        bot.edit(message_id, f"⌛ Expired (not approved in time): {describe(s)}")


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Add TELEGRAM_BOT_TOKEN to .env first.")
    result = requests.get(API.format(token=token, method="getUpdates"), timeout=15).json()
    chats = {
        u["message"]["chat"]["id"]: u["message"]["chat"].get("first_name", "")
        for u in result.get("result", [])
        if "message" in u
    }
    if not chats:
        print("No messages found. Send any message to your bot in Telegram, then run this again.")
    for chat_id, name in chats.items():
        print(f"Chat ID: {chat_id}  ({name})")