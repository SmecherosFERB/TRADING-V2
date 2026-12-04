from app.store import BarStore
from scripts.strategy_lab import adopt, gate_filter, run_lab
from tests.engine.setups.helpers import random_walk


def _store(tmp_path):
    store = BarStore(tmp_path)
    for k in range(3):
        store.save("stocks", f"S{k}", random_walk(900, seed=k, drift=0.0015, vol=0.025))
    store.save("stocks", "SPY", random_walk(900, seed=99, drift=0.0008, vol=0.01))
    return store


def test_run_lab_rows(tmp_path):
    rows, trades = run_lab(_store(tmp_path), "stocks", ["pullback", "high52"],
                           {"fixed": {}, "trail_ema20": {"plan.exit_mode": "trail_ema20"}})
    keys = {(r["variant"], r["setup"], r["period"]) for r in rows}
    assert ("fixed", "ALL", "older") in keys and ("trail_ema20", "pullback", "recent") in keys
    r = next(x for x in rows if x["variant"] == "fixed" and x["setup"] == "ALL" and x["period"] == "older")
    assert {"n", "win_rate", "win_ci", "expectancy", "expectancy_ci", "total_r", "max_dd_r", "profit_factor"} <= set(r)
    assert set(trades) == {"fixed", "trail_ema20"} and all("bucket" in t for t in trades["fixed"])


def row(variant, period, exp, total):
    return {"variant": variant, "setup": "ALL", "period": period, "n": 100, "expectancy": exp, "total_r": total}


def test_adopt_requires_both_periods_and_recent_total():
    rows = [row("fixed", "older", 0.10, 50), row("fixed", "recent", 0.10, 40),
            row("a", "older", 0.20, 60), row("a", "recent", 0.15, 45),     # passes
            row("b", "older", 0.30, 90), row("b", "recent", 0.09, 60),     # recent expectancy lower
            row("c", "older", 0.20, 60), row("c", "recent", 0.20, 30),     # recent total lower
            row("d", "older", 0.25, 70), row("d", "recent", 0.18, 41)]     # passes, higher recent expectancy
    assert adopt(rows, "fixed", ["a", "b", "c", "d"]) == "d"
    assert adopt(rows[:2] + rows[4:8], "fixed", ["b", "c"]) == "fixed"


def test_gate_filter_drops_trades_in_losing_market_state():
    from datetime import date, timedelta

    d0 = date(2020, 1, 1)
    bad = [{"symbol": "X", "signal_date": d0 + timedelta(days=i), "exit_date": d0 + timedelta(days=i + 2), "r": -1.0,
            "bucket": "bear"} for i in range(30)]
    later = {"symbol": "Y", "signal_date": d0 + timedelta(days=100), "exit_date": d0 + timedelta(days=103), "r": 2.0,
             "bucket": "bear"}
    bull = {**later, "bucket": "bull"}
    kept = gate_filter(bad + [later, bull])
    assert later not in kept and bull in kept and len(kept) == 31


def test_variant_overrides_reach_crypto_even_when_crypto_has_its_own_value(monkeypatch):
    import copy

    from app import config
    from scripts.strategy_lab import market_overrides

    d = copy.deepcopy(config.load_defaults())
    d["crypto_overrides"]["plan"] = {"exit_mode": "fixed"}
    monkeypatch.setattr(config, "load_defaults", lambda: d)
    ov = market_overrides({"plan.exit_mode": "chandelier", "odds.shrink_k": 10}, "crypto")
    assert ov == {"crypto_overrides.plan.exit_mode": "chandelier", "odds.shrink_k": 10}
    config.set_overrides(ov)
    assert config.get_param("plan.exit_mode", "crypto") == "chandelier"
    assert market_overrides({"plan.exit_mode": "chandelier"}, "stocks") == {"plan.exit_mode": "chandelier"}


def test_run_lab_on_crypto_with_btc_benchmark(tmp_path):
    store = BarStore(tmp_path)
    for k in range(3):
        store.save("crypto", f"C{k}", random_walk(900, seed=k, drift=0.002, vol=0.04))
    store.save("crypto", "BTC", random_walk(900, seed=98, drift=0.001, vol=0.03))
    rows, trades = run_lab(store, "crypto", ["pullback"], {"fixed": {"plan.exit_mode": "fixed"}}, benchmark="BTC")
    assert trades["fixed"] and all(t["symbol"] != "BTC" for t in trades["fixed"])
    assert any(t["bucket"] for t in trades["fixed"])
