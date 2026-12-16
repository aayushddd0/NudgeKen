import pytest

from nudgeken.rules import get_rules, is_style_allowed, suggested_limits


def test_f1_blocks_scalping():
    assert not is_style_allowed("f1_student", "scalping")


def test_f1_allows_long_term():
    assert is_style_allowed("f1_student", "long_term")


def test_us_resident_allows_scalping():
    assert is_style_allowed("us_resident", "scalping")


def test_f1_has_monthly_trade_cap():
    assert suggested_limits("f1_student")["max_trades_per_month"] == 5


def test_f1_has_no_income_based_cap():
    limits = suggested_limits("f1_student", gross_income=50000)
    assert limits["yearly_invest_cap"] is None


def test_us_cap_is_15_percent_of_income():
    limits = suggested_limits("us_resident", gross_income=100000)
    assert limits["yearly_invest_cap"] == 15000


def test_cap_drops_without_emergency_fund():
    limits = suggested_limits(
        "us_resident", gross_income=100000, has_emergency_fund=False
    )
    assert limits["yearly_invest_cap"] == 5000


def test_unknown_status_raises_error():
    with pytest.raises(ValueError):
        get_rules("tourist")