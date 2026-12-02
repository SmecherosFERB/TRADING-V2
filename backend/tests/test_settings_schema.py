from datetime import date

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
    ok, err = validate({"setups.enabled.vcp": False}, {})
    assert err == {} and ok == {"setups.enabled.vcp": False}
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
    assert db.setup_stats_updated(conn, "stocks") is None
