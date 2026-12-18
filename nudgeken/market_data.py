"""Price data from Yahoo Finance (via yfinance)."""

import pandas as pd
import yfinance as yf


def get_price_history(tickers: list[str], period: str = "1y") -> pd.DataFrame:
    """Daily closing prices: one column per ticker, one row per day."""
    tickers = [t.upper() for t in tickers]
    data = yf.download(tickers, period=period, auto_adjust=True, progress=False)
    if data.empty:
        raise ValueError(f"No price data found for {tickers}")
    close = data["Close"]
    if isinstance(close, pd.Series):
        close = close.to_frame(name=tickers[0])
    return close.dropna(how="all")


def get_latest_prices(tickers: list[str]) -> dict[str, float]:
    """Most recent closing price for each ticker that has data."""
    history = get_price_history(tickers, period="5d")
    latest = history.ffill().iloc[-1]
    return {ticker: float(price) for ticker, price in latest.items() if pd.notna(price)}