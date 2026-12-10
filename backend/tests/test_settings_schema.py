
from app import db
from app.settings_schema import SCHEMA, current, validate


def test_schema_keys_exist_in_defaults():
    from app.config import effective_defaults

    d = effective_defaults()
    for f in SCHEMA:
        cur = d
        for part in f.key.split("."):
            assert part in cur, f.key
            cur = cur[part]


def test_validate_ranges_and_types():
    _, err = validate({"odds.max_bars": 500}, {})
    assert "odds.max_bars" in err
    _, err = validate({"costs.stocks": "abc"}, {})
    assert "costs.stocks" in err
    ok, err = validate({"strategies.pullback.enabled": False}, {})
    assert err == {} and ok == {"strategies.pullback.enabled": False}
    _, err = validate({"made.up": 1}, {})
    assert err["made.up"] == "Unknown setting"


def test_validate_cross_field():
    _, err = validate({"scoring.watch_min_score": 80}, {})
    assert "scoring.watch_min_score" in err
    _, err = validate({"plan.min_atr_mult": 4}, {})
    assert "plan.min_atr_mult" in err


def test_time_field_roundtrip():
    ok, err = validate({"schedule.stocks": "17:05"}, {})
    assert err == {} and ok == {"schedule.stocks.hour": 17, "schedule.stocks.minute": 5}
    f = next(x for x in current(ok) if x["key"] == "schedule.stocks")
    assert f["value"] == "17:05" and f["default"] == "16:20" and f["overridden"] is True
    _, err = validate({"schedule.stocks": "25:00"}, {})
    assert "schedule.stocks" in err


def test_overrides_storage_and_reset(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.put_overrides(conn, {"odds.max_bars": 30, "schedule.crypto.hour": 1, "schedule.crypto.minute": 5})
    assert db.get_overrides(conn)["odds.max_bars"] == 30
    assert "overrides" not in db.get_settings(conn)
    db.delete_overrides(conn, ["schedule.crypto"])
    assert db.get_overrides(conn) == {"odds.max_bars": 30}
    db.delete_overrides(conn, None)
    assert db.get_overrides(conn) == {}


def test_mark_setup_stats_stale(tmp_path):
    from app.models import OddsResult

    conn = db.connect(tmp_path / "t.db")
    db.save_setup_stats(conn, "stocks", "vcp", {"all": OddsResult(40, 0.5, 1.9, 0.3, False)})
    db.mark_setup_stats_stale(conn)
    assert db.setup_stats_updated(conn, "stocks").year == 1970


def test_mark_stale_keeps_stats_usable_and_scopes_market(tmp_path):
    from app.models import OddsResult

    conn = db.connect(tmp_path / "t.db")
    db.save_setup_stats(conn, "stocks", "vcp", {"all": OddsResult(40, 0.5, 1.9, 0.3, False)})
    db.save_setup_stats(conn, "crypto", "vcp", {"all": OddsResult(35, 0.5, 1.9, 0.3, False)})
    db.mark_setup_stats_stale(conn, "stocks")
    assert db.get_setup_stats(conn, "stocks", "vcp", "all").n == 40  # still usable
    assert db.setup_stats_updated(conn, "stocks").year == 1970  # but due for refresh
    assert db.setup_stats_updated(conn, "crypto").year != 1970
    # a partial refresh during a run keeps MIN(updated_at) old until every setup is redone
    db.save_setup_stats(conn, "stocks", "momentum_burst", {"all": OddsResult(31, 0.5, 1.9, 0.3, False)})
    assert db.setup_stats_updated(conn, "stocks").year == 1970


def test_score_weights_are_settings():
    from app.config import set_overrides
    from app.engine.scoring import score_signal
    from tests.engine.test_scoring import cand, odds, regime

    keys = {f.key for f in SCHEMA}
    assert {"scoring.weights.setup", "scoring.weights.relative_strength", "scoring.weights.history",
            "scoring.weights.liquidity", "scoring.weights.regime"} <= keys
    set_overrides({"scoring.weights.setup": 50, "scoring.weights.regime": 0})
    s, br = score_signal(cand(), 1.0, odds(20, exp=0.6), regime(100), "stocks")
    assert br["setup"] == 50 and br["regime"] == 0 and s == 105.0


def test_crypto_exit_rule_is_its_own_setting():
    from app.config import get_param, set_overrides, strategy_scope
    from app.settings_schema import SCHEMA

    paths = {f.key for f in SCHEMA}
    assert "strategies.pullback.crypto.plan.exit_mode" in paths       # every strategy has its own, per market
    with strategy_scope("pullback"):
        assert get_param("plan.exit_mode", "crypto") == "trail_ema20"  # adopted by the crypto lab (2026-12-04)
        assert get_param("plan.exit_mode", "stocks") == "partial_trail"
        set_overrides({"strategies.pullback.crypto.plan.exit_mode": "fixed", "strategies.pullback.plan.exit_mode": "chandelier"})
        assert get_param("plan.exit_mode", "crypto") == "fixed" and get_param("plan.exit_mode", "stocks") == "chandelier"
    set_overrides({})


def test_crypto_score_weights_are_their_own_setting():
    from app.config import get_param
    from app.settings_schema import SCHEMA

    assert get_param("scoring.weights", "crypto") == {"setup": 30, "relative_strength": 20, "history": 25,
                                                      "liquidity": 10, "regime": 15}   # crypto score lab: not adopted
    assert get_param("scoring.weights", "stocks") == {"setup": 30, "relative_strength": 20, "history": 25,
                                                      "liquidity": 10, "regime": 15}
    keys = {f.key for f in SCHEMA}
    assert {f"crypto_overrides.scoring.weights.{c}" for c in ("setup", "relative_strength", "history", "liquidity",
                                                               "regime")} <= keys


def test_weights_must_add_up_to_at_least_the_confirmed_threshold():
    from app.settings_schema import validate

    _, err = validate({"crypto_overrides.scoring.weights.regime": 0, "crypto_overrides.scoring.weights.setup": 0}, {})
    assert "crypto_overrides.scoring.weights.regime" in err and "Confirmed" in err["crypto_overrides.scoring.weights.regime"]
    _, err = validate({"scoring.weights.setup": 0}, {})                 # stocks: 70 left — still reachable
    assert err == {}
    _, err = validate({"scoring.weights.setup": 0, "scoring.weights.history": 0}, {})
    assert "scoring.weights.setup" in err
