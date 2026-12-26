# NudgeKen

An AI-assisted trading assistant that analyzes your portfolio, suggests trades, explains them in
plain English, and executes **only with your approval**. It runs in **paper-trading mode** (practice
money) while the strategy is tested.

Built around one idea: **the AI explains, the rules decide.** Trades come from a tested
optimization engine and a risk checker. The LLM only puts their output into words, so a bad AI
answer can never become a bad trade.

## Features
- **Trader profile with status-based rules.** Onboarding asks your status (F-1/J-1 student,
  OPT/H-1B, US resident), style and risk tolerance, then applies matching rules. For example,
  F-1 mode allows only long-term investing with a monthly trade cap, to stay within passive-investing
  guidance for student visas.
- **Editable risk limits** (max % per trade, max % per stock, monthly trade cap, yearly investing
  cap based on income), with an audit log of every change.
- **Risk checker:** every trade, manual or suggested, must pass all rules. It returns every
  reason a trade is blocked, not just the first.
- **Rebalancing suggestions:** targets a long-only minimum-variance portfolio (the best
  out-of-sample strategy in my [portfolio optimizer project](https://github.com/aayushddd0/portfolio-optimizer-ga)),
  and only suggests trades when a stock drifts 5+ points from target.
- **AI briefing:** Claude explains the suggestions in plain English, grounded only in the app's
  own numbers. Falls back to a rule-based briefing with no API key or on any error.
- **Approve-before-trade:** each suggestion is re-checked against the latest portfolio right
  before you approve it.
  - **Congress trade context:** recent STOCK Act disclosures for each suggested stock, including how
  many days late they were disclosed. Shown as context only, never as a trade trigger.
  Congress trade data: [Bargo](https://www.bargo.ai/free-apis/congress).
  - **Phone approvals:** suggestions are sent to Telegram with Approve / Skip buttons. Taps are
  accepted only from the owner's chat, re-checked against the risk rules at tap time, and expire
  after 30 minutes.

## Architecture

```mermaid
flowchart LR
    A[Trader profile<br/>status, style, limits] --> D
    B[Market data<br/>yfinance prices] --> C
    C[Optimizer<br/>long-only min-variance] --> D[Suggestion engine<br/>drift + trade sizing]
    P[Paper portfolio<br/>cash, holdings, history] --> D
    D --> R{Risk checker}
    R -- blocked --> X[Shown with reasons]
    R -- allowed --> L[AI briefing<br/>Claude, grounded]
    L --> U[User approves?]
    U -- yes --> R2{Re-check} --> P
```

## Design decisions
- **The LLM never chooses trades.** Its input is a fact sheet built from the app's data, and the
  prompt forbids inventing numbers or suggesting trades outside the list.
- **Checking is separate from executing.** `check_trade` only reads. The same checker will guard
  real Robinhood orders later without changes.
- **Small trades by design.** Each trade is capped by the per-trade limit, so reaching a target can
  take several steps. No single trade can do much damage.
- **Secrets stay out of the code.** API keys live in `.env`, which is git-ignored. Personal data
  (`data/`, `logs/`) is never committed.

## Demo
![Demo](docs/demo.gif)
Inside Docs folder named demo.gif
## Run it
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m nudgeken.main
python -m pytest        # 67 tests, all offline (APIs are mocked)
```
Optional: add `ANTHROPIC_API_KEY=your_key` to a `.env` file for AI-written briefings.

## Roadmap
- [x] Trader profile, status-based rules and editable limits
- [x] Paper trading with live prices and a risk checker
- [x] Trade history and yearly investing cap
- [x] Min-variance rebalancing suggestions
- [x] AI briefing with offline fallback
- [ ] Daily loss limit
- [x] News sentiment signals (from my [news sentiment project](https://github.com/aayushddd0/news-sentiment-signal))
- [x] Politician-trade(Congress trade context (Bargo API))
- [ ] influencer signals
- [x] Phone notifications with one-tap approve
- [ ] Real trading through Robinhood's agentic account, after extended paper testing

> Personal project for learning, run in paper-trading mode. It is a personal tool and is not offered as a public app or service. Not financial advice.
