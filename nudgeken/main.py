"""NudgeKen entry point. Run with: python -m nudgeken.main"""

from copy import deepcopy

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


def main() -> None:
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
        print("  6. Quit")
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
        elif choice in ("4", "5"):
            portfolio = load_portfolio() or setup_portfolio()
            if choice == "4":
                show_portfolio(profile, portfolio)
            else:
                paper_trade(profile, portfolio)
        elif choice == "6":
            print("Bye!")
            break
        else:
            print("Invalid choice.")


if __name__ == "__main__":
    main()