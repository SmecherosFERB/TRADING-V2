"""Signals against random picks of the same day (new-edges program, round 3)."""
from datetime import date

import pandas as pd
import pytest

from app import db
from app.config import set_overrides
from app.engine import chance
from app.engine.actions import apply_limits
from app.store import BarStore
from tests.factories import make_bars
from tests.test_db import make_signal


def trade(**kw):
    return {"id": 1, "market": "stocks", "symbol": "SIG", "setup": "momentum_burst", "signal_date": "2020-06-01", "entry_type": "next_open",
            "entry_date": "2020-06-02", "entry": 100.0, "stop": 95.0, "exit_mode": "fixed", "direction": "long", "r": 1.0} | kw


def market(n=160, rivals=12, drift=1.0):
    flat = make_bars([100.0] * n)
    return {"SIG": flat, **{f"R{i:02d}": make_bars([50.0 * drift ** k for k in range(n)]) for i in range(rivals)}}


def test_rivals_are_other_names_bought_the_same_day_with_the_same_rules():
    flat, n = chance.random_result(trade(), market(), cost=0.0)
    assert n == 12 and flat == pytest.approx(0.0, abs=0.02)
    rising, _ = chance.random_result(trade(), market(drift=1.01), cost=0.0)
    assert rising > 1.5                                                          # a rising market lifts the rivals too
    assert chance.random_result(trade(), market(rivals=5), cost=0.0) is None      # too few names to call it chance


def test_no_verdict_while_the_rivals_could_still_be_open():
    late = str(market()["SIG"].index[-10].date())
    assert chance.random_result(trade(signal_date=late, entry_date=late), market(), cost=0.0) is None


def test_a_buy_stops_rivals_start_after_its_fill():
    bars = market()
    jump = [50.0] * 109 + [60.0] * 51                    # every rival jumps between the signal and the signal's fill
    for s in list(bars)[1:]:
        bars[s] = make_bars(jump, spread=0.03)
    days = [str(d.date()) for d in bars["SIG"].index]
    before = trade(signal_date=days[106], entry_date=days[111])
    assert chance.random_result(before, bars, 0.0)[0] > 0.5
    assert chance.random_result(before | {"entry_type": "buy_stop"}, bars, 0.0)[0] == pytest.approx(0.0, abs=0.05)


def test_the_verdict_needs_a_hundred_trades_and_t_two():
    assert chance.verdict(99, 1.0, 9.0) == "too_early"
    assert chance.verdict(100, 0.1, 2.0) == "beats_chance"
    assert chance.verdict(100, 0.1, 1.9) == "no_better" and chance.verdict(500, -0.1, -4.0) == "no_better"


def test_trades_of_one_week_count_once():
    d = pd.DataFrame({"day": pd.to_datetime(["2026-01-05"] * 50 + ["2026-01-12", "2026-01-19"]), "r": [1.0] * 50 + [0.0, 0.5], "twin": 0.0})
    t, weeks = chance.weekly_t(d)
    assert weeks == 3 and t < 2


def test_a_closed_signal_gets_its_rivals_after_the_run(tmp_path):
    conn, store = db.connect(tmp_path / "t.db"), BarStore(tmp_path / "bars")
    for s, b in market().items():
        store.save("stocks", s, b)
    run = db.start_run(conn, "stocks", date(2020, 6, 1))
    sid = db.upsert_signal(conn, run, make_signal("SIG", d=date(2020, 6, 1)))
    conn.execute("UPDATE signals SET setup='momentum_burst', entry_type='next_open' WHERE id=?", (sid,))
    conn.execute("UPDATE outcomes SET state='target', r=2.0, entry_date='2020-06-02', exit_date='2020-06-10' WHERE signal_id=?", (sid,))
    conn.commit()
    assert chance.update(conn, store, "stocks") == 1 and chance.update(conn, store, "stocks") == 0
    live = chance.scoreboard(conn)[("momentum_burst", "stocks")]["live"]
    assert live["n"] == 1 and live["signal_r"] == 2.0 and live["verdict"] == "too_early"


@pytest.mark.shipped
def test_signals_get_no_money_until_the_switch_is_on():
    s = {"id": 1, "market": "stocks", "symbol": "AAA", "setup": "pullback", "status": "confirmed", "action": "buy", "score": 80, "entry": 100.0,
         "stop": 95.0, "qty": 10, "risk_amount": 50, "reasons": [], "outcome": {"state": "pending"}, "context": {}, "sizing": None}
    settings = {"capital": 10000}
    now = apply_limits([s], [], settings)[0]["action_now"]
    assert now["action"] == "wait" and now["watch_only"] and now["reasons"][0].startswith("Watch only: Trend pullback")
    set_overrides({"strategies.pullback.money": True, "strategies.core_book.capital_pct": 30})
    now = apply_limits([s], [], settings)[0]["action_now"]
    assert now["action"] in ("buy", "buy_half") and "watch_only" not in now
