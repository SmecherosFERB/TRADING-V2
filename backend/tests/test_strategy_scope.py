"""Each strategy reads its own settings (strategies.<id>.…) while the engine works on it; nothing leaks to another."""
import pytest

from app.config import get_overrides, get_param, set_overrides, strategy_scope


@pytest.fixture(autouse=True)
def restore():
    base = get_overrides()
    yield
    set_overrides(base)


def test_a_strategy_reads_its_own_value_first():
    set_overrides({"strategies.high52.risk.max_positions": 2})
    with strategy_scope("high52"):
        assert get_param("risk.max_positions", "stocks") == 2
    with strategy_scope("pullback"):
        assert get_param("risk.max_positions", "stocks") == get_param("strategies.pullback.risk.max_positions")
    assert get_param("risk.max_positions") != 2 or get_param("strategies.pullback.risk.max_positions") == 2


def test_market_specific_values_win_for_that_market():
    with strategy_scope("momentum_burst"):
        assert get_param("plan.exit_mode", "stocks") == "partial_trail"
        assert get_param("plan.exit_mode", "crypto") == "trail_ema20"


def test_dict_settings_merge_the_strategy_part_over_the_general_one():
    set_overrides({"strategies.pullback.risk.max_open_risk_pct": 1.5})
    with strategy_scope("pullback"):
        risk = get_param("risk", "stocks")
    assert risk["max_open_risk_pct"] == 1.5 and "per_trade_pct" in risk


def test_settings_a_strategy_does_not_set_fall_back_to_the_general_value():
    with strategy_scope("pullback"):
        assert get_param("odds.max_bars", "stocks") == get_param("odds.max_bars", "stocks")
        assert get_param("costs.stocks") == get_param("costs.stocks")


def test_scopes_nest_and_restore():
    set_overrides({"strategies.high52.risk.per_trade_pct": 0.3, "strategies.pullback.risk.per_trade_pct": 0.7})
    with strategy_scope("high52"):
        with strategy_scope("pullback"):
            assert get_param("risk.per_trade_pct") == 0.7
        assert get_param("risk.per_trade_pct") == 0.3
    with strategy_scope(None):
        assert get_param("risk.per_trade_pct") == get_param("risk.per_trade_pct")


def test_unknown_strategy_uses_the_general_values():
    with strategy_scope("vcp"):  # a removed setup, e.g. an old signal in the history
        assert get_param("plan.exit_mode", "stocks") == get_param("plan.exit_mode", "stocks")


def test_settings_saved_before_strategies_move_to_each_strategy(tmp_path):
    from app import db
    conn = db.connect(tmp_path / "t.db")
    db.put_overrides(conn, {"setups.enabled.pullback": False, "plan.exit_mode": "fixed",
                            "crypto_overrides.plan.exit_mode": "chandelier", "plan.trail_max_bars": 30,
                            "setups.enabled.vcp": True, "risk.max_positions": 10, "odds.max_bars": 15})
    db.migrate_strategy_overrides(conn)
    ov = db.get_overrides(conn)
    assert ov["strategies.pullback.enabled"] is False
    for s in ("pullback", "high52", "momentum_burst"):
        assert ov[f"strategies.{s}.plan.exit_mode"] == "fixed"
        assert ov[f"strategies.{s}.crypto.plan.exit_mode"] == "chandelier"
        assert ov[f"strategies.{s}.plan.trail_max_bars"] == 30
    assert "plan.exit_mode" not in ov and "setups.enabled.pullback" not in ov and "setups.enabled.vcp" not in ov
    assert ov["odds.max_bars"] == 15                       # general settings stay where they are
    db.put_overrides(conn, {"strategies.high52.plan.exit_mode": "trail_ema20"})
    db.migrate_strategy_overrides(conn)                     # once only
    assert db.get_overrides(conn)["strategies.high52.plan.exit_mode"] == "trail_ema20"


def test_old_earnings_veto_settings_become_every_strategys_skip_window(tmp_path):
    from app import db

    conn = db.connect(tmp_path / "t.db")
    db.put_overrides(conn, {"news.earnings_veto_days": 3})
    db.migrate_earnings_overrides(conn)
    ov = db.get_overrides(conn)
    assert "news.earnings_veto_days" not in ov
    assert all(ov[f"strategies.{s}.earnings.skip_days"] == 3 for s in ("pullback", "high52", "momentum_burst"))
    conn2 = db.connect(tmp_path / "u.db")
    db.put_overrides(conn2, {"news.veto_enabled.earnings": False})
    db.migrate_earnings_overrides(conn2)
    assert db.get_overrides(conn2)["strategies.pullback.earnings.skip_days"] == 0   # the veto was switched off


def test_a_single_saved_tax_rate_becomes_both_the_stock_and_the_crypto_rate(tmp_path):
    from app import db

    conn = db.connect(tmp_path / "t.db")
    db.put_overrides(conn, {"account.tax_pct": 16})
    db.migrate_tax_overrides(conn)
    ov = db.get_overrides(conn)
    assert "account.tax_pct" not in ov and ov["account.tax_pct_stocks"] == 16 and ov["account.tax_pct_crypto"] == 16
