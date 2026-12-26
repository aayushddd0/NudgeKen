"""Influencer inbox: send posts (screenshots or captions) to your Telegram bot,
Claude reads them, and you confirm each extracted call with one tap before it's logged."""

import re

INBOX_MINUTES = 30
HANDLE = re.compile(r"@([\w.]+)")


def describe_extraction(x) -> str:
    if not x.calls:
        return "No clear stock call found in that post." + (f"\n{x.summary}" if x.summary else "")
    lines = [f"From: {x.influencer}"]
    lines += [f"- {c.side.upper()} {c.ticker} (confidence {c.confidence:.0%})" for c in x.calls]
    if x.summary:
        lines.append(x.summary)
    lines.append("Log these calls?")
    return "\n".join(lines)


def handle_event(bot, event, pending: dict, extractor, on_log, next_key) -> None:
    """Handle one Telegram event: read a new post, or act on a Log/Ignore tap."""
    if event["kind"] == "message":
        text = event.get("text") or ""
        if not event.get("photo_id") and not text.strip():
            return
        bot.send("Reading the post...")
        try:
            image = bot.download_file(event["photo_id"]) if event.get("photo_id") else None
            x = extractor(text, image)
        except Exception as error:
            bot.send(f"Couldn't read that post: {error}")
            return
        if x is None:
            bot.send("AI reading is unavailable (no ANTHROPIC_API_KEY).")
            return
        if not x.influencer:
            match = HANDLE.search(text)  # fall back to a handle typed in the caption
            x.influencer = match.group(1) if match else "unknown"
        if not x.calls:
            bot.send(describe_extraction(x))
            return
        key = next_key()
        pending[key] = (x, text)
        bot.send(describe_extraction(x), buttons=[("✅ Log", f"log:{key}"), ("❌ Ignore", f"ignore:{key}")])

    elif event["kind"] == "tap":
        action, _, key = event["data"].partition(":")
        if key not in pending:
            bot.answer(event["id"], "Already handled")
            return
        x, note = pending.pop(key)
        if action == "log":
            bot.answer(event["id"], "Logged")
            bot.send(on_log(x, note))
        else:
            bot.answer(event["id"], "Ignored")
            bot.send(f"Ignored the post from {x.influencer}.")