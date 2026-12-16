"""Trader profile: onboarding questions, saving, loading and editing."""

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from nudgeken.rules import STATUSES, STYLES, get_rules, suggested_limits

PROFILE_PATH = Path("data/profile.json")
CHANGE_LOG_PATH = Path("logs/profile_changes.log")
RISK_LEVELS = {"low": "Low", "medium": "Medium", "high": "High"}


@dataclass
class TraderProfile:
    status: str
    style: str
    risk: str
    monthly_capital: float
    occupation: str = ""
    gross_income: float = 0.0
    has_emergency_fund: bool = True
    has_high_interest_debt: bool = False
    blocked_tickers: list[str] = field(default_factory=list)
    limits: dict = field(default_factory=dict)


# ---------- input helpers ----------

def ask_choice(question: str, options: dict) -> str:
    keys = list(options)
    print(f"\n{question}")
    for i, key in enumerate(keys, start=1):
        print(f"  {i}. {options[key]}")
    while True:
        answer = input("Enter a number: ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(keys):
            return keys[int(answer) - 1]
        print("Invalid choice, try again.")


def ask_number(question: str) -> float:
    while True:
        answer = input(f"\n{question} ").strip().replace(",", "").replace("$", "")
        try:
            value = float(answer)
            if value >= 0:
                return value
        except ValueError:
            pass
        print("Please enter a positive number.")


def ask_yes_no(question: str) -> bool:
    while True:
        answer = input(f"\n{question} (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please type y or n.")


# ---------- onboarding ----------

def run_onboarding() -> TraderProfile:
    print("\n=== NudgeKen setup ===")
    status = ask_choice("What is your status?", STATUSES)
    rules = get_rules(status)
    print(f"\nRules for this status: {rules.note}")

    allowed_styles = {k: v for k, v in STYLES.items() if k in rules.allowed_styles}
    style = ask_choice("What is your trading style?", allowed_styles)
    risk = ask_choice("What is your risk tolerance?", RISK_LEVELS)
    monthly_capital = ask_number("How much can you invest next month? ($)")

    profile = TraderProfile(
        status=status, style=style, risk=risk, monthly_capital=monthly_capital
    )

    if status != "f1_student":
        profile.occupation = input("\nWhat is your occupation? ").strip()
        profile.gross_income = ask_number("What is your gross yearly income? ($)")
        profile.has_emergency_fund = ask_yes_no(
            "Do you have an emergency fund (3+ months of expenses)?"
        )
        profile.has_high_interest_debt = ask_yes_no(
            "Do you have high-interest debt (like credit cards)?"
        )
        if ask_yes_no("Does your job restrict which stocks you can trade?"):
            tickers = input("Enter blocked tickers, separated by commas: ")
            profile.blocked_tickers = [
                t.strip().upper() for t in tickers.split(",") if t.strip()
            ]

    profile.limits = suggested_limits(
        status,
        profile.gross_income,
        profile.has_emergency_fund,
        profile.has_high_interest_debt,
    )
    print("\nSuggested limits:")
    show_limits(profile)
    if not ask_yes_no("Use these limits?"):
        edit_limits(profile)
    return profile


# ---------- viewing and editing ----------

def show_limits(profile: TraderProfile) -> None:
    for key, value in profile.limits.items():
        shown = "no limit" if value is None else value
        print(f"  {key}: {shown}")


def show_profile(profile: TraderProfile) -> None:
    print("\n--- Your profile ---")
    print(f"  Status: {STATUSES[profile.status]}")
    print(f"  Style: {STYLES[profile.style]}")
    print(f"  Risk: {profile.risk}")
    print(f"  Monthly capital: ${profile.monthly_capital:,.2f}")
    if profile.status != "f1_student":
        print(f"  Occupation: {profile.occupation}")
        print(f"  Gross income: ${profile.gross_income:,.2f}")
        print(f"  Blocked tickers: {profile.blocked_tickers or 'none'}")
    print("  Limits:")
    show_limits(profile)


def edit_limits(profile: TraderProfile) -> None:
    print("\nPress Enter to keep a value, or type 'none' for no limit.")
    for key, value in profile.limits.items():
        answer = input(f"  {key} [{value}]: ").strip().lower()
        if answer == "":
            continue
        if answer == "none":
            profile.limits[key] = None
            continue
        try:
            number = float(answer)
            profile.limits[key] = int(number) if number.is_integer() else number
        except ValueError:
            print("    Not a number, kept the old value.")


# ---------- saving, loading and change log ----------

def save_profile(profile: TraderProfile, path: Path = PROFILE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(profile), indent=2))


def load_profile(path: Path = PROFILE_PATH) -> TraderProfile | None:
    if not path.exists():
        return None
    return TraderProfile(**json.loads(path.read_text()))


def log_changes(old: TraderProfile, new: TraderProfile, path: Path = CHANGE_LOG_PATH) -> None:
    old_data, new_data = asdict(old), asdict(new)
    changes = [
        f"{key}: {old_data[key]} -> {new_data[key]}"
        for key in old_data
        if old_data[key] != new_data[key]
    ]
    if not changes:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with path.open("a") as f:
        for line in changes:
            f.write(f"[{stamp}] {line}\n")