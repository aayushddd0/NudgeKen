"""Plain-English briefing of NudgeKen's suggestions.
An LLM explains the trades. It never chooses them: the rebalancing engine
and risk checker decide, and the LLM only puts their output into words."""

import os

from nudgeken.rules import STATUSES, get_rules

DEFAULT_MODEL = "claude-haiku-5-5"

SYSTEM_PROMPT = (
    "You are NudgeKen, a cautious portfolio assistant. Explain the suggested trades to the "
    "user in plain English, in under 120 words. Use ONLY the facts given: never invent "
    "prices, news, or numbers. Never recommend trades that are not in the list, and never "
    "encourage getting around a BLOCKED rule. If recent news is given, mention any strongly "
    "negative news as a reason to review carefully, without predicting prices. If Congress "
    "trades are given, mention them as context and note they were disclosed weeks late. "
    "If influencer calls are given, treat them as unverified opinions, never as a reason on "
    "their own. If the investor is an international student, briefly note that the bot keeps "
    "their trading passive. End with: 'This is not financial advice.'"
)


def build_context(
    profile, portfolio, prices, targets, suggestions, news=None, congress=None, influencers=None
) -> str:
    """Turn the numbers into a short fact sheet for the LLM."""
    total = portfolio.total_value(prices)
    weights = portfolio.weights(prices)
    cap = profile.limits.get("max_trades_per_month")
    lines = [
        f"Investor status: {STATUSES[profile.status]}. Rules: {get_rules(profile.status).note}",
        f"Style: {profile.style}. Risk tolerance: {profile.risk}.",
        f"Portfolio value: ${total:,.2f} (cash ${portfolio.cash:,.2f}). "
        f"Can invest next month: ${profile.monthly_capital:,.2f}.",
        f"Trades used this month: {portfolio.trades_in_month()} of "
        f"{cap if cap is not None else 'unlimited'}.",
        "Current vs. lowest-risk target weights:",
    ]
    for ticker in sorted(set(targets) | set(weights)):
        lines.append(
            f"- {ticker}: now {weights.get(ticker, 0):.1f}%, target {targets.get(ticker, 0) * 100:.1f}%"
        )
    lines.append("Suggested trades (from the rebalancing engine, already checked by risk rules):")
    for s in suggestions:
        status = "ALLOWED" if s.allowed else "BLOCKED: " + "; ".join(s.problems)
        lines.append(
            f"- {s.trade.side.upper()} {s.trade.shares} {s.trade.ticker} "
            f"(~${s.trade.amount:,.2f}) [{status}]"
        )
    if not suggestions:
        lines.append("- none")
    if news:
        lines.append(
            "Recent news (FinBERT sentiment, -1 to +1). Context only: research showed it "
            "does not predict next-day returns:"
        )
        for ticker, n in news.items():
            if n.count:
                lines.append(
                    f'- {ticker}: {n.count} headlines, average {n.avg_sentiment:+.2f}; '
                    f'most negative: "{n.most_negative}"'
                )
    if congress:
        lines.append("Congress trades in the last 90 days (STOCK Act disclosures). Context only:")
        for ticker, c in congress.items():
            if c.count:
                late = f", disclosed about {c.avg_days_late:.0f} days after trading" if c.avg_days_late is not None else ""
                lines.append(
                    f"- {ticker}: {c.buys} buys, {c.sells} sales by {len(c.members)} member(s){late}"
                )
    if influencers:
        lines.append(
            "Influencer calls the user logged manually in the last 60 days "
            "(unverified opinions, context only):"
        )
        for ticker, i in influencers.items():
            if i.count:
                lines.append(
                    f"- {ticker}: {i.buys} buy, {i.sells} sell calls by {', '.join(i.influencers)}"
                )
    return "\n".join(lines)


def fallback_briefing(suggestions) -> str:
    """Simple briefing used when there's no API key or the AI call fails."""
    if not suggestions:
        return "Your portfolio is close to its lowest-risk target. Nothing to do right now."
    allowed = [s for s in suggestions if s.allowed]
    blocked = [s for s in suggestions if not s.allowed]
    parts = []
    if allowed:
        trades = ", ".join(f"{s.trade.side} {s.trade.ticker}" for s in allowed)
        parts.append(f"{len(allowed)} trade(s) would move you toward your lowest-risk mix: {trades}.")
    if blocked:
        parts.append(f"{len(blocked)} blocked by your rules (e.g. {blocked[0].problems[0]}).")
    parts.append("Each trade is kept small to stay within your per-trade limit.")
    return " ".join(parts)


def ai_briefing(context: str, client=None, model: str | None = None) -> str | None:
    """Ask Claude to explain the suggestions. Returns None if no API key is set."""
    if client is None:
        if not os.getenv("ANTHROPIC_API_KEY"):
            return None
        from anthropic import Anthropic

        client = Anthropic()
    message = client.messages.create(
        model=model or os.getenv("NUDGEKEN_MODEL", DEFAULT_MODEL),
        max_tokens=400,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": context}],
    )
    return "".join(block.text for block in message.content if block.type == "text").strip()


def get_briefing(
    profile, portfolio, prices, targets, suggestions,
    client=None, news=None, congress=None, influencers=None,
) -> str:
    """AI briefing if possible, otherwise the simple fallback. Never crashes the app."""
    try:
        context = build_context(
            profile, portfolio, prices, targets, suggestions, news, congress, influencers
        )
        text = ai_briefing(context, client)
        if text:
            return text
    except Exception as error:
        print(f"(AI briefing unavailable: {error})")
    return fallback_briefing(suggestions)