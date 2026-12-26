"""NudgeKen entry point. Run with: python -m nudgeken.main"""

from copy import deepcopy
from dotenv import load_dotenv

from nudgeken.briefing import get_briefing
from nudgeken.news import news_for
from nudgeken.congress import ATTRIBUTION, congress_for
import time

from nudgeken.engine import analyze
from nudgeken.notify import APPROVAL_MINUTES, TelegramBot, process_taps, send_for_approval

from nudgeken.market_data import get_latest_prices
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
from nudgeken.suggest import compute_targets, suggest_rebalance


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


def run_suggestions(profile, portfolio: Portfolio) -> None:
    print(f"\nWatchlist: {', '.join(portfolio.watchlist) or 'empty'}")
    extra = input("Add tickers to consider (comma separated, Enter to skip): ").strip()
    if extra:
        for ticker in extra.split(","):
            ticker = ticker.strip().upper()
            if ticker and ticker not in portfolio.watchlist:
                portfolio.watchlist.append(ticker)
        save_portfolio(portfolio)

    tickers = sorted(set(portfolio.holdings) | set(portfolio.watchlist))
    if len(tickers) < 2:
        print("\nAdd at least 2 stocks (holdings + watchlist) so NudgeKen can suggest a mix.")
        return

    print("\nAnalyzing 1 year of prices...")
    try:
        targets = compute_targets(tickers, profile.limits.get("max_position_pct") or 100)
    except Exception as error:
        print(f"Couldn't analyze: {error}")
        return
    prices = fetch_prices(tickers)
    if prices is None:
        return

    print("\nLowest-risk target mix:")
    for ticker, weight in sorted(targets.items(), key=lambda kv: -kv[1]):
        print(f"  {ticker}: {weight * 100:.1f}%")

    news = {}
    if ask_yes_no("\nCheck recent news for these stocks? (about 1 minute)"):
        print("Reading recent headlines...")
        news = news_for(tickers)
        if not news:
            print("  (No FINNHUB_API_KEY in .env, so news was skipped.)")

    congress = {}
    if ask_yes_no("Check recent Congress trades for these stocks? (free, a few seconds)"):
        print("Reading STOCK Act disclosures...")
        congress = congress_for(tickers)

    suggestions = suggest_rebalance(profile, portfolio, prices, targets)
    if not suggestions:
        print("\nYour portfolio is close to its target. No trades suggested.")
        return

    print("\n=== NudgeKen suggestions ===")
    for i, s in enumerate(suggestions, start=1):
        t = s.trade
        status = "OK" if s.allowed else "BLOCKED"
        print(f"\n{i}. [{status}] {t.side.upper()} {t.shares} {t.ticker} (~${t.amount:,.2f})")
        print(f"   Why: {s.reason}")

        summary = news.get(t.ticker)
        if summary and summary.count:
            print(f"   News: {summary.count} recent headlines, sentiment {summary.avg_sentiment:+.2f}")
            if summary.alert and t.side == "buy":
                print("   !! Recent news is strongly negative. Review it before approving.")
                print(f'      "{summary.most_negative[:90]}"')

        c = congress.get(t.ticker)
        if c and c.count:
            late = f", about {c.avg_days_late:.0f} days late" if c.avg_days_late is not None else ""
            print(
                f"   Congress (90 days): {c.buys} buys, {c.sells} sales by {len(c.members)} member(s)"
                f"; latest disclosed {c.latest_disclosure}{late}"
            )

        for problem in s.problems:
            print(f"   - {problem}")

    if congress:
        print(f"\n{ATTRIBUTION}")

    print("\n--- NudgeKen briefing ---")
    print(get_briefing(profile, portfolio, prices, targets, suggestions, news=news, congress=congress))

    for s in suggestions:
        if not s.allowed:
            continue
        t = s.trade
        problems = check_trade(profile, portfolio, t, prices)  # re-check: earlier approvals change things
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
        profile, portfolio, a.prices, a.targets, a.suggestions, news=a.news, congress=a.congress
    )
    if a.congress:
        briefing += f"\n\n{ATTRIBUTION}"
    pending = send_for_approval(bot, a.suggestions, briefing, a.news, a.congress)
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
        print("  8. Quit")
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
        elif choice in ("4", "5", "6", "7"):
            portfolio = load_portfolio() or setup_portfolio()
            if choice == "4":
                show_portfolio(profile, portfolio)
            elif choice == "5":
                paper_trade(profile, portfolio)
            elif choice == "6":
                run_suggestions(profile, portfolio)
            else:
                phone_approvals(profile, portfolio)
        elif choice == "8":
            print("Bye!")
            break
        else:
            print("Invalid choice.")


if __name__ == "__main__":
    main()