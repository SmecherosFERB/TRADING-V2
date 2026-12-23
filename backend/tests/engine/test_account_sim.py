"""The whole-account simulator (design 2026-12-12, U2): portfolio sleeves + signal trades with limits and cash."""
from datetime import date

import pandas as pd
import pytest

from app.engine.account_sim import Idle, simulate_account

IDX = pd.bdate_range("2024-01-01", "2024-03-29")


def flat(v=0.0):
    return pd.Series(v, index=IDX)


def trade(sym, setup, d0, d1, r, risk_frac=0.05):
    return {"symbol": sym, "setup": setup, "signal_date": date.fromisoformat(d0), "exit_date": date.fromisoformat(d1),
            "r": r, "risk_frac": risk_frac}


def test_a_sleeve_grows_with_its_returns_and_is_reset_to_its_share_each_month():
    up = flat(0.001)                                               # +0.1% a day
    res = simulate_account({"A": (up, 0.5)}, [], IDX)
    eq = res["equity"]
    jan_end = eq.loc[:"2024-01-31"].iloc[-1]
    assert jan_end == pytest.approx(0.5 + 0.5 * 1.001 ** 23, rel=1e-9)   # half in cash, half compounding (23 days)
    assert res["sleeves"]["A"].loc["2024-02-01"] == pytest.approx(jan_end * 0.5 * 1.001, rel=1e-9)  # reset, then grows


def test_signal_trades_book_r_times_the_risk_at_exit_and_respect_the_limits():
    trades = [trade("X", "pullback", "2024-01-02", "2024-01-10", 2.0),
              trade("X", "high52", "2024-01-03", "2024-01-11", 1.0),          # same symbol open: skipped
              *[trade(f"S{i}", "pullback", "2024-01-04", "2024-01-20", -1.0) for i in range(5)]]   # only 3 more fit (4 max)
    res = simulate_account({}, trades, IDX, risk_pct=0.005, max_positions=4)
    taken = res["taken"]
    assert [t["symbol"] for t in taken] == ["X", "S0", "S1", "S2"]
    eq = res["equity"]
    assert eq.loc["2024-01-10"] == pytest.approx(1 + 2.0 * 0.005, rel=1e-9)
    assert eq.iloc[-1] == pytest.approx(1 + 0.01 - 3 * 0.005 * eq.loc["2024-01-04"], rel=1e-6)


def test_the_cash_budget_cuts_signal_positions_when_the_portfolios_use_the_money():
    # 90% in a sleeve: 10% free cash; a 0.5%-risk trade with a 2% stop is worth 25% of the account → cut to 10%
    trades = [trade("X", "pullback", "2024-01-02", "2024-01-10", 1.0, risk_frac=0.02)]
    res = simulate_account({"A": (flat(), 0.9)}, trades, IDX, risk_pct=0.005)
    t = res["taken"][0]
    assert t["size"] == pytest.approx(0.10 / 0.25, rel=1e-6)
    assert res["equity"].loc["2024-01-10"] == pytest.approx(1 + 0.005 * 0.4, rel=1e-9)
    tiny = simulate_account({"A": (flat(), 0.98)}, trades, IDX, risk_pct=0.005)   # 2% free: under a quarter → skipped
    assert tiny["taken"] == [] and tiny["skipped_cash"] == 1
    free = simulate_account({"A": (flat(), 0.98)}, trades, IDX, risk_pct=0.005, cash_check=False)
    assert len(free["taken"]) == 1


def test_the_crypto_cap_limits_crypto_trades_after_the_crypto_portfolios_and_leaves_stocks_alone():
    # 20% of the account in crypto portfolios, cap 35% → 15% room for crypto signal positions (10% each here)
    trades = [{**trade("C1", "momentum_burst", "2024-01-02", "2024-01-20", 1.0), "market": "crypto"},
              {**trade("C2", "momentum_burst", "2024-01-02", "2024-01-20", 1.0), "market": "crypto"},
              {**trade("S1", "pullback", "2024-01-02", "2024-01-20", 1.0), "market": "stocks"}]
    capped = simulate_account({}, trades, IDX, risk_pct=0.005, crypto_cap=0.35, crypto_reserved=0.20)
    sizes = {t["symbol"]: t["size"] for t in capped["taken"]}
    assert sizes["C1"] == 1.0 and sizes["C2"] == pytest.approx(0.5) and sizes["S1"] == 1.0
    assert capped["skipped_crypto_cap"] == 0
    free = simulate_account({}, trades, IDX, risk_pct=0.005)
    assert all(t["size"] == 1.0 for t in free["taken"])


def test_a_seed_shuffles_only_the_order_within_a_day_and_is_repeatable():
    idx = pd.bdate_range("2024-01-01", periods=30)
    day = idx[2].date()
    trades = [{"symbol": s, "setup": "x", "signal_date": day, "exit_date": idx[9].date(), "r": 1.0, "risk_frac": 0.05}
              for s in "ABCDEFGH"]
    late = {**trades[0], "symbol": "AAA", "signal_date": idx[4].date()}
    pick = lambda seed: [t["symbol"] for t in simulate_account({}, [*trades, late], idx, max_positions=2, seed=seed)["taken"]]   # noqa: E731
    assert pick(None) == ["A", "B"] and pick(3) == pick(3)
    assert len({tuple(pick(s)) for s in range(10)}) > 3 and all("AAA" not in pick(s) for s in range(10))


def test_an_open_trade_is_valued_at_every_close():
    marks = [(IDX[2], -0.5), (IDX[3], -0.8), (IDX[4], 1.5)]
    t = {**trade("X", "pullback", str(IDX[1].date()), str(IDX[6].date()), 2.0), "marks": marks}
    eq = simulate_account({}, [t], IDX, risk_pct=0.01)["equity"]
    want = [1, 1, 0.995, 0.992, 1.015, 1.015, 1.02, 1.02]          # day 5 has no price: the last one counts
    assert eq.iloc[:8].tolist() == pytest.approx(want)
    assert (eq / eq.cummax() - 1).min() == pytest.approx(-0.008)   # booked only at the exit it would have shown none


def test_idle_cash_earns_its_return_and_pays_for_every_move():
    half = {"A": (flat(), 0.5)}
    eq = simulate_account(half, [], IDX, idle=Idle(flat(0.001)))["equity"]
    assert eq.iloc[0] == 1.0                                        # parked at the first close, earns from the next day
    assert eq.iloc[3] == pytest.approx(0.5 + 0.5 * 1.001 ** 3)
    paid = simulate_account({}, [], IDX, idle=Idle(flat(), cost=0.01))["equity"]
    assert paid.iloc[0] == pytest.approx(0.99) and paid.iloc[-1] == pytest.approx(0.99)      # moved in once, never again
    t = trade("X", "pullback", str(IDX[2].date()), str(IDX[5].date()), 0.0, risk_frac=0.05)  # ties up 10% for 3 days
    busy = simulate_account({}, [t], IDX, risk_pct=0.005, idle=Idle(flat(0.001)))["equity"]
    assert busy.iloc[2] == pytest.approx(1.001 ** 2)
    assert busy.iloc[4] / busy.iloc[3] == pytest.approx(1.0009, abs=1e-6)
