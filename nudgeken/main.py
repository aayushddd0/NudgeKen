"""NudgeKen entry point. Run with: python -m nudgeken.main"""

import time
from copy import deepcopy
from datetime import date
import os
from itertools import count

from nudgeken.ai_extract import extract_calls
from nudgeken.inbox import INBOX_MINUTES, handle_event

from dotenv import load_dotenv

from nudgeken.briefing import get_briefing
from nudgeken.congress import ATTRIBUTION
from nudgeken.engine import analyze
from nudgeken.influencers import (
    BENCHMARK,
    InfluencerCall,
    extract_tickers,
    load_calls,
    make_calls,
    save_calls,
    track_record,
)
from nudgeken.market_data import get_latest_prices
from nudgeken.notify import APPROVAL_MINUTES, TelegramBot, process_taps, send_for_approval
from nudgeken.portfolio import Portfolio, Trade, load_portfolio, save_portfolio
from nudgeken.profile import (
    ask_choice,
    ask_number,
    ask_yes_no,
    edit_limits,
    load_profile,
    log_changes,
    run_onboarding,
    save_profile,
    show_profile,
)
from nudgeken.risk import check_trade


def setup_portfolio() -> Portfolio:
    print("\n=== Paper portfolio setup (practice money, not real) ===")
    portfolio = Portfolio(cash=ask_number("Starting cash? ($)"))
    print("\nAdd stocks you already hold. Press Enter on ticker to finish.")
    while True:
        ticker = input("  Ticker: ").strip().upper()
        if not ticker:
            break
        portfolio.holdings[ticker] = ask_number(f"  Shares of {ticker}?")
    save_portfolio(portfolio)
    return portfolio


def fetch_prices(tickers: list[str]) -> dict[str, float] | None:
    if not tickers:
        return {}
    try:
        return get_latest_prices(tickers)
    except Exception as error:
        print(f"\nCouldn't get prices: {error}")
        return None


def show_portfolio(profile, portfolio: Portfolio) -> None:
    prices = fetch_prices(list(portfolio.holdings))
    if prices is None:
        return
    weights = portfolio.weights(prices)
    print("\n--- Paper portfolio ---")
    for ticker, shares in portfolio.holdings.items():
        price = prices.get(ticker, 0.0)
        print(
            f"  {ticker}: {shares} shares x ${price:,.2f} = "
            f"${shares * price:,.2f} ({weights.get(ticker, 0):.1f}%)"
        )
    print(f"  Cash: ${portfolio.cash:,.2f}")
    print(f"  Total: ${portfolio.total_value(prices):,.2f}")
    cap = profile.limits.get("max_trades_per_month")
    print(f"  Trades this month: {portfolio.trades_in_month()} / {cap or 'no limit'}")
    print(f"  Watchlist: {', '.join(portfolio.watchlist) or 'empty'}")
    if portfolio.history:
        print("  Recent trades:")
        for t in portfolio.history[-5:]:
            print(f"    {t['date']} {t['side'].upper()} {t['shares']} {t['ticker']} @ ${t['price']:,.2f}")


def paper_trade(profile, portfolio: Portfolio) -> None:
    ticker = input("\nTicker: ").strip().upper()
    side = ask_choice("Buy or sell?", {"buy": "Buy", "sell": "Sell"})
    shares = ask_number("How many shares? (decimals allowed)")

    prices = fetch_prices(sorted(set(portfolio.holdings) | {ticker}))
    if prices is None:
        return
    if ticker not in prices:
        print(f"\nNo price found for {ticker}. Check the ticker.")
        return

    trade = Trade(ticker=ticker, side=side, shares=shares, price=prices[ticker])
    problems = check_trade(profile, portfolio, trade, prices)
    if problems:
        print("\nBLOCKED by your rules:")
        for problem in problems:
            print(f"  - {problem}")
        return

    print(f"\n{side.upper()} {shares} {ticker} at ${trade.price:,.2f} = ${trade.amount:,.2f}")
    if ask_yes_no("Approve this paper trade?"):
        portfolio.apply_trade(trade)
        save_portfolio(portfolio)
        print("Done. Trade recorded.")
    else:
        print("Cancelled.")


def print_context(ticker: str, side: str, a) -> None:
    """News, Congress and influencer context for one suggestion."""
    n = a.news.get(ticker)
    if n and n.count:
        print(f"   News: {n.count} recent headlines, sentiment {n.avg_sentiment:+.2f}")
        if n.alert and side == "buy":
            print("   !! Recent news is strongly negative. Review it before approving.")
            print(f'      "{n.most_negative[:90]}"')
    c = a.congress.get(ticker)
    if c and c.count:
        late = f", about {c.avg_days_late:.0f} days late" if c.avg_days_late is not None else ""
        print(
            f"   Congress (90 days): {c.buys} buys, {c.sells} sales by {len(c.members)} member(s)"
            f"; latest disclosed {c.latest_disclosure}{late}"
        )
    i = a.influencers.get(ticker)
    if i and i.count:
        print(
            f"   Influencers (your log, 60 days): {i.buys} buy, {i.sells} sell calls "
            f"by {', '.join(i.influencers)}"
        )


def run_suggestions(profile, portfolio: Portfolio) -> None:
    print(f"\nWatchlist: {', '.join(portfolio.watchlist) or 'empty'}")
    extra = input("Add tickers to consider (comma separated, Enter to skip): ").strip()
    if extra:
        for ticker in extra.split(","):
            ticker = ticker.strip().upper()
            if ticker and ticker not in portfolio.watchlist:
                portfolio.watchlist.append(ticker)
        save_portfolio(portfolio)

    with_news = ask_yes_no("\nCheck recent news? (about 1 minute)")
    with_congress = ask_yes_no("Check recent Congress trades? (a few seconds)")
    print("\nAnalyzing 1 year of prices...")
    try:
        a = analyze(profile, portfolio, with_news, with_congress)
    except Exception as error:
        print(f"Couldn't analyze: {error}")
        return
    if with_news and not a.news:
        print("  (No FINNHUB_API_KEY in .env, so news was skipped.)")

    print("\nLowest-risk target mix:")
    for ticker, weight in sorted(a.targets.items(), key=lambda kv: -kv[1]):
        print(f"  {ticker}: {weight * 100:.1f}%")

    if not a.suggestions:
        print("\nYour portfolio is close to its target. No trades suggested.")
        return

    print("\n=== NudgeKen suggestions ===")
    for i, s in enumerate(a.suggestions, start=1):
        t = s.trade
        status = "OK" if s.allowed else "BLOCKED"
        print(f"\n{i}. [{status}] {t.side.upper()} {t.shares} {t.ticker} (~${t.amount:,.2f})")
        print(f"   Why: {s.reason}")
        print_context(t.ticker, t.side, a)
        for problem in s.problems:
            print(f"   - {problem}")

    if a.congress:
        print(f"\n{ATTRIBUTION}")

    print("\n--- NudgeKen briefing ---")
    print(get_briefing(
        profile, portfolio, a.prices, a.targets, a.suggestions,
        news=a.news, congress=a.congress, influencers=a.influencers,
    ))

    for s in a.suggestions:
        if not s.allowed:
            continue
        t = s.trade
        problems = check_trade(profile, portfolio, t, a.prices)  # re-check: earlier approvals change things
        if problems:
            print(f"\nSkipping {t.side} {t.ticker}: {problems[0]}")
            continue
        if ask_yes_no(f"\nApprove: {t.side.upper()} {t.shares} {t.ticker} for ~${t.amount:,.2f}?"):
            portfolio.apply_trade(t)
            save_portfolio(portfolio)
            print("  Done.")


def phone_approvals(profile, portfolio: Portfolio) -> None:
    bot = TelegramBot.from_env()
    if bot is None:
        print("\nAdd TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to .env first.")
        return
    with_news = ask_yes_no("\nInclude recent news? (about 1 minute)")
    with_congress = ask_yes_no("Include Congress trades?")
    print("Analyzing...")
    try:
        a = analyze(profile, portfolio, with_news, with_congress)
    except Exception as error:
        print(f"Couldn't analyze: {error}")
        return

    briefing = get_briefing(
        profile, portfolio, a.prices, a.targets, a.suggestions,
        news=a.news, congress=a.congress, influencers=a.influencers,
    )
    if a.congress:
        briefing += f"\n\n{ATTRIBUTION}"
    pending = send_for_approval(bot, a.suggestions, briefing, a.news, a.congress, a.influencers)
    if not pending:
        print("Sent the briefing to your phone. No allowed trades to approve right now.")
        return

    def on_approve(s):
        problems = check_trade(profile, portfolio, s.trade, a.prices)  # re-check at tap time
        if problems:
            return False, problems[0]
        portfolio.apply_trade(s.trade)
        save_portfolio(portfolio)
        print(f"  Approved from phone: {s.trade.side} {s.trade.shares} {s.trade.ticker}")
        return True, f"Recorded in your paper portfolio (~${s.trade.amount:,.2f})"

    print(f"Sent {len(pending)} trade(s) to your phone. Waiting up to {APPROVAL_MINUTES} minutes for taps...")
    print("(Press Ctrl+C to stop waiting early.)")
    try:
        process_taps(bot, pending, on_approve, deadline=time.time() + APPROVAL_MINUTES * 60)
    except KeyboardInterrupt:
        print("\nStopped waiting.")
    print("Phone approvals finished.")


def log_influencer(portfolio: Portfolio) -> None:
    calls = load_calls()
    known = sorted({c.influencer for c in calls})
    if known:
        print(f"\nInfluencers you've logged: {', '.join(known)}")
    name = input("\nInfluencer name or handle (e.g. charan.invests): ").strip().lstrip("@")
    if not name:
        return

    text = input("Paste the post caption (or press Enter to type tickers): ").strip()
    tickers = extract_tickers(text) if text else []
    if tickers:
        print(f"Found tickers: {', '.join(tickers)}")
    if not tickers or not ask_yes_no("Use these tickers?"):
        typed = input("Tickers (comma separated): ")
        tickers = [t.strip().upper() for t in typed.split(",") if t.strip()]
    if not tickers:
        return

    prices = fetch_prices(tickers + [BENCHMARK])
    if prices is None or BENCHMARK not in prices:
        print("Couldn't get prices, so nothing was logged.")
        return

    today = date.today().isoformat()
    for ticker in tickers:
        if ticker not in prices:
            print(f"  No price for {ticker}, skipped.")
            continue
        side = ask_choice(
            f"Was {name} buying or selling {ticker}?",
            {"buy": "Buying / bullish", "sell": "Selling / bearish"},
        )
        calls.append(InfluencerCall(name, ticker, side, today, prices[ticker], prices[BENCHMARK], note=text[:200]))
        if side == "buy" and ticker not in portfolio.watchlist and ticker not in portfolio.holdings:
            portfolio.watchlist.append(ticker)
            print(f"  Added {ticker} to your watchlist.")
    save_calls(calls)
    save_portfolio(portfolio)
    print("Logged. NudgeKen will show these as context and track how they perform.")


def show_track_record() -> None:
    calls = load_calls()
    if not calls:
        print("\nNo influencer calls logged yet. Use option 8 first.")
        return
    prices = fetch_prices(sorted({c.ticker for c in calls}) + [BENCHMARK])
    if prices is None:
        return
    print("\n--- Influencer track record (vs. SPY since each call was logged) ---")
    for row in track_record(calls, prices):
        print(
            f"  {row['influencer']}: {row['calls']} call(s), average {row['avg_vs_spy_pct']:+.1f}% vs SPY, "
            f"beat SPY {row['hit_rate_pct']:.0f}% of the time"
        )
    print("  (A few calls is mostly luck. Judge an influencer after 20+ calls.)")

def influencer_inbox(portfolio: Portfolio) -> None:
    bot = TelegramBot.from_env()
    if bot is None:
        print("\nAdd TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to .env first.")
        return
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("\nAI reading needs ANTHROPIC_API_KEY in .env. Until then, use option 8 to log by hand.")
        return

    def on_log(x, note):
        tickers = [c.ticker for c in x.calls]
        prices = fetch_prices(tickers + [BENCHMARK])
        if not prices or BENCHMARK not in prices:
            return "Couldn't get prices, so nothing was logged."
        new = make_calls(x.influencer, [(c.ticker, c.side) for c in x.calls], prices, date.today().isoformat(), note)
        calls = load_calls()
        calls.extend(new)
        save_calls(calls)
        for c in new:
            if c.side == "buy" and c.ticker not in portfolio.watchlist and c.ticker not in portfolio.holdings:
                portfolio.watchlist.append(c.ticker)
        save_portfolio(portfolio)
        print(f"  Logged {len(new)} call(s) from {x.influencer}")
        message = f"Logged {len(new)} call(s) from {x.influencer}: " + ", ".join(f"{c.side} {c.ticker}" for c in new)
        missing = sorted(set(tickers) - {c.ticker for c in new})
        if missing:
            message += f"\nNo price found for: {', '.join(missing)}"
        return message

    keys = count(1)
    pending = {}
    bot.send(
        f"📥 NudgeKen inbox is open for {INBOX_MINUTES} minutes.\n"
        "Send a screenshot of an influencer's post (as a photo) or paste the caption.\n"
        "If the handle isn't visible, type it in the photo caption, e.g. @charan.invests"
    )
    print(f"\nInbox open for {INBOX_MINUTES} minutes. Send screenshots or captions to your bot.")
    print("(Press Ctrl+C to close it early.)")
    deadline = time.time() + INBOX_MINUTES * 60
    try:
        while time.time() < deadline:
            for event in bot.poll():
                handle_event(bot, event, pending, extract_calls, on_log, lambda: str(next(keys)))
    except KeyboardInterrupt:
        print("\nInbox closed.")
    bot.send("📥 Inbox closed.")
def main() -> None:
    load_dotenv()
    profile = load_profile()
    if profile is None:
        profile = run_onboarding()
        save_profile(profile)
        print("\nProfile saved.")

    while True:
        print("\n=== NudgeKen ===")
        print("  1. View my profile")
        print("  2. Redo setup (status, income or style changed)")
        print("  3. Edit my limits")
        print("  4. View paper portfolio")
        print("  5. Make a paper trade")
        print("  6. Get suggestions")
        print("  7. Send suggestions to my phone")
        print("  8. Log an influencer call")
        print("  9. Influencer track record")
        print("  10. Influencer inbox (AI reads posts you send to your bot)")
        print("  11. Quit")
        choice = input("Enter a number: ").strip()

        if choice == "1":
            show_profile(profile)
        elif choice == "2":
            new_profile = run_onboarding()
            log_changes(profile, new_profile)
            save_profile(new_profile)
            profile = new_profile
            print("\nProfile updated.")
        elif choice == "3":
            old_profile = deepcopy(profile)
            edit_limits(profile)
            log_changes(old_profile, profile)
            save_profile(profile)
            print("\nLimits updated.")
        elif choice in ("4", "5", "6", "7", "8"):
            portfolio = load_portfolio() or setup_portfolio()
            if choice == "4":
                show_portfolio(profile, portfolio)
            elif choice == "5":
                paper_trade(profile, portfolio)
            elif choice == "6":
                run_suggestions(profile, portfolio)
            elif choice == "7":
                phone_approvals(profile, portfolio)
            else:
                log_influencer(portfolio)
        elif choice == "9":
            show_track_record()
        elif choice == "10":
            influencer_inbox(load_portfolio() or setup_portfolio())
        elif choice == "11":
            print("Bye!")
            break
        else:
            print("Invalid choice.")


if __name__ == "__main__":
    main()