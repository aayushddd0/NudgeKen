from nudgeken.profile import TraderProfile, load_profile, log_changes, save_profile


def make_profile():
    return TraderProfile(
        status="f1_student", style="long_term", risk="low", monthly_capital=200
    )


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "profile.json"
    profile = make_profile()
    save_profile(profile, path)
    assert load_profile(path) == profile


def test_load_missing_profile_returns_none(tmp_path):
    assert load_profile(tmp_path / "missing.json") is None


def test_change_log_records_changes(tmp_path):
    path = tmp_path / "changes.log"
    old = make_profile()
    new = make_profile()
    new.monthly_capital = 500
    log_changes(old, new, path)
    assert "monthly_capital: 200 -> 500" in path.read_text()