from datetime import date, timedelta

import pytest

from app.store import BarStore
from scripts.score_lab import (
    COMPONENTS,
    adopt_weights,
    build_rows,
    fit_weights,
    quintiles,
    rank_corr,
    round_to_total,
    score,
    top_expectancy,
)
from tests.engine.setups.helpers import random_walk


def test_quintiles_keep_ties_together():
    vals = [0, 0, 0, 0, 0, 0, 1, 2, 3, 4]
    g = quintiles(vals)
    assert len({g[i] for i in range(6)}) == 1          # the six zeros share one group
    assert g[9] == max(g) and g[0] == min(g)
    assert quintiles([5, 5, 5, 5]) == [0, 0, 0, 0]     # a single distinct value → one group


def test_fit_weights_proportional_to_positive_spread():
    rows = []
    for i in range(100):
        good = i / 99                      # predicts R
        bad = 1 - i / 99                   # predicts R backwards
        rows.append({"u": {"setup": good, "relative_strength": bad, "history": 0.0, "liquidity": good,
                           "regime": 0.5}, "r": -1 + 2 * i / 99})
    w = fit_weights(rows)
    assert w["relative_strength"] == 0 and w["history"] == 0 and w["regime"] == 0   # no positive spread / one group
    assert w["setup"] == 50 and w["liquidity"] == 50 and sum(w.values()) == 100


def test_fit_weights_none_when_nothing_predicts():
    rows = [{"u": {c: 0.5 for c in COMPONENTS}, "r": float(i % 3 - 1)} for i in range(50)]
    assert fit_weights(rows) is None


def test_round_to_total():
    assert round_to_total({"a": 1.0, "b": 1.0, "c": 1.0}, 100) == {"a": 34, "b": 33, "c": 33}
    assert sum(round_to_total({"a": 0.2, "b": 0.7, "c": 0.1}, 100).values()) == 100


def test_score_and_top_expectancy_and_rank_corr():
    rows = [{"u": {c: i / 9 for c in COMPONENTS}, "r": float(i)} for i in range(10)]
    w = {"setup": 30, "relative_strength": 20, "history": 25, "liquidity": 10, "regime": 15}
    s = score(rows, w)
    assert s[0] == 0 and s[9] == pytest.approx(100)
    assert top_expectancy(rows, s, 0.3) == pytest.approx(8.0)      # top 3 → R 7, 8, 9
    assert rank_corr(s, [r["r"] for r in rows]) == pytest.approx(1.0)
    assert rank_corr([1, 1, 1], [1, 2, 3]) is None


def test_adopt_weights_needs_both_conditions():
    # new score ranks recent trades perfectly; today's score backwards
    recent = [{"u": {"setup": i / 9, "relative_strength": 1 - i / 9, "history": 0, "liquidity": 0, "regime": 0},
               "r": float(i)} for i in range(10)]
    cur = {"setup": 0, "relative_strength": 100, "history": 0, "liquidity": 0, "regime": 0}
    new = {"setup": 100, "relative_strength": 0, "history": 0, "liquidity": 0, "regime": 0}
    ok, m = adopt_weights(recent, cur, new)
    assert ok and m["new"]["top30"] > m["current"]["top30"] and m["new"]["rank_corr"] > m["current"]["rank_corr"]
    assert adopt_weights(recent, new, cur)[0] is False
    assert adopt_weights(recent, cur, None)[0] is False


def test_build_rows_components_without_lookahead(tmp_path):
    store = BarStore(tmp_path)
    for k in range(4):
        store.save("stocks", f"S{k}", random_walk(900, seed=k, drift=0.0015, vol=0.025))
    store.save("stocks", "SPY", random_walk(900, seed=99, drift=0.0008, vol=0.01))
    rows = build_rows(store, "stocks", ["pullback", "high52"], "SPY")
    assert rows, "synthetic data should produce trades"
    for r in rows:
        assert set(r["u"]) == set(COMPONENTS) and all(0 <= v <= 1 for v in r["u"].values())
        assert r["u"]["regime"] in (0.5, 0.75, 1.0)    # regime < 40 → the live app says No buy to longs
        assert r["hist_exp"] is None or r["hist_exp"] > 0          # only trades the app could act on
    # the first trades have no exited history yet → history component 0
    first = min(rows, key=lambda r: r["signal_date"])
    assert first["u"]["history"] == 0
    # relative strength on a date uses closes up to that date only: truncating the future does not change it
    cut = max(r["signal_date"] for r in rows) - timedelta(days=200)
    early = [r for r in rows if r["signal_date"] < cut - timedelta(days=40)]
    store2 = BarStore(tmp_path / "trunc")
    for k in range(4):
        b = store.load("stocks", f"S{k}")
        store2.save("stocks", f"S{k}", b[b.index < str(cut)])
    spy = store.load("stocks", "SPY")
    store2.save("stocks", "SPY", spy[spy.index < str(cut)])
    rows2 = {(r["symbol"], r["setup"], r["signal_date"]): r for r in build_rows(store2, "stocks", ["pullback", "high52"], "SPY")}
    same = [r for r in early if (r["symbol"], r["setup"], r["signal_date"]) in rows2]
    assert same
    for r in same:
        r2 = rows2[(r["symbol"], r["setup"], r["signal_date"])]
        assert r2["u"]["relative_strength"] == pytest.approx(r["u"]["relative_strength"])
        assert r2["u"]["regime"] == r["u"]["regime"]
    assert isinstance(first["signal_date"], date)


def test_group_labels_show_share_not_quintile_numbers():
    from scripts.score_lab import _fmt_q

    txt = _fmt_q([{"group": 0, "n": 25, "expectancy": 0.1, "win_rate": 0.4},
                  {"group": 1, "n": 75, "expectancy": 0.2, "win_rate": 0.5}])
    assert txt.startswith("G1 (25%): +0.100R / 40%") and "G2 (75%)" in txt and "Q1" not in txt


def test_crypto_override_helper_is_public():
    from app.config import has_crypto_override

    assert has_crypto_override("plan.exit_mode") and not has_crypto_override("odds.max_bars")
