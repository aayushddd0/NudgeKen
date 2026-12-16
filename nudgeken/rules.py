"""Status-based trading rules and suggested risk limits for NudgeKen."""

from dataclasses import dataclass

STATUSES = {
    "f1_student": "International student (F-1/J-1)",
    "opt_h1b": "OPT / STEM OPT / H-1B",
    "us_resident": "US citizen or green card holder",
}

STYLES = {
    "long_term": "Long-term (buy and hold)",
    "swing": "Swing (days to weeks)",
    "scalping": "Scalping / day trading",
}


@dataclass(frozen=True)
class StatusRules:
    allowed_styles: tuple[str, ...]
    allow_margin: bool
    allow_options: bool
    max_trades_per_month: int | None  # None means no cap
    note: str


RULES = {
    "f1_student": StatusRules(
        allowed_styles=("long_term",),
        allow_margin=False,
        allow_options=False,
        max_trades_per_month=5,
        note="Passive investing only. Confirm with your international student office.",
    ),
    "opt_h1b": StatusRules(
        allowed_styles=("long_term", "swing"),
        allow_margin=False,
        allow_options=False,
        max_trades_per_month=10,
        note="Mostly passive. Avoid day trading on a work visa.",
    ),
    "us_resident": StatusRules(
        allowed_styles=("long_term", "swing", "scalping"),
        allow_margin=True,
        allow_options=True,
        max_trades_per_month=None,
        note="All styles allowed. Check whether your employer restricts trading.",
    ),
}


def get_rules(status: str) -> StatusRules:
    """Return the rule set for a status, or raise an error if it's unknown."""
    if status not in RULES:
        raise ValueError(f"Unknown status: {status}")
    return RULES[status]


def is_style_allowed(status: str, style: str) -> bool:
    """Check whether a trading style is allowed for this status."""
    return style in get_rules(status).allowed_styles


def suggested_limits(
    status: str,
    gross_income: float = 0.0,
    has_emergency_fund: bool = True,
    has_high_interest_debt: bool = False,
) -> dict:
    """Build the default risk limits. The user can change any of these."""
    rules = get_rules(status)
    limits = {
        "max_trade_pct": 5.0,        # max % of portfolio in a single trade
        "max_position_pct": 20.0,    # max % of portfolio in a single stock
        "daily_loss_pct": 2.0,       # pause the bot after losing this % in a day
        "max_trades_per_month": rules.max_trades_per_month,
        "yearly_invest_cap": None,   # dollars per year; None means no cap
    }
    if status != "f1_student" and gross_income > 0:
        rate = 0.15
        if not has_emergency_fund or has_high_interest_debt:
            rate = 0.05
        limits["yearly_invest_cap"] = round(gross_income * rate, 2)
    return limits