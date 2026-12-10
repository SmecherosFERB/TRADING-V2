from app.engine.actions import apply_limits, open_risk

SETTINGS = {"capital": 10000, "risk_pct": 1.0}


def sig(id_, symbol, score, action="buy", state="pending", sector="Technology", entry=100.0, stop=95.0, market="stocks"):
    return {"id": id_, "market": market, "symbol": symbol, "score": score, "status": "confirmed", "action": action,
            "entry": entry, "stop": stop, "signal_date": "2026-12-01",
            "outcome": {"state": state} if state else None, "context": {"sector": sector} if sector else None,
            "sizing": {"entries": "yes", "exposure_ceiling": 100.0}}


def pos(symbol, entry=50.0, stop=45.0, qty=10.0, sector="Energy", market="stocks"):
    return {"symbol": symbol, "market": market, "entry": entry, "stop": stop, "qty": qty, "sector": sector,
            "status": "open"}


def act(rows, sid):
    return next(r for r in rows if r["id"] == sid)["action_now"]


def test_expired_after_trigger_window_or_triggered():
    out = apply_limits([sig(1, "A", 80, state="not_triggered"), sig(2, "B", 80, state="open"), sig(3, "C", 80)], [], SETTINGS)
    assert act(out, 1)["action"] == "expired" and act(out, 2)["action"] == "expired"
    assert act(out, 3) == {"action": "buy", "qty": 20, "risk_amount": 100.0, "reasons": []}


def test_already_holding_becomes_wait():
    out = apply_limits([sig(1, "ABSI", 80)], [pos("ABSI")], SETTINGS)
    assert act(out, 1)["action"] == "wait" and act(out, 1)["reasons"] == ["Already holding ABSI"]


def test_two_buys_budget_for_one():
    held = [pos("XOM", entry=50, stop=45, qty=110)]  # 550 open risk = 5.5% of 10,000
    out = apply_limits([sig(1, "LOW", 70), sig(2, "HIGH", 80)], held, SETTINGS)
    high, low = act(out, 2), act(out, 1)
    assert high["action"] == "buy" and high["qty"] == 10 and high["risk_amount"] == 50.0
    assert "resized" in high["reasons"][0]
    assert low["action"] == "wait" and low["reasons"] == ["Portfolio limit: 5.5% of 6% risk already open + 0.5% reserved for "
                                                        "higher-ranked BUYs today"]


def test_count_and_sector_limits():
    eight = [pos(f"P{i}", qty=1, sector=f"S{i}") for i in range(8)]
    assert act(apply_limits([sig(1, "A", 80)], eight, SETTINGS), 1)["reasons"] == ["8 of 8 positions open"]
    tech = [pos("T1", qty=1, sector="Technology"), pos("T2", qty=1, sector="Technology")]
    out = apply_limits([sig(1, "A", 80), sig(2, "B", 75, sector=None)], tech, SETTINGS)
    assert act(out, 1)["reasons"] == ["2 of 2 positions in Technology"]
    assert act(out, 2)["action"] == "buy"


def test_crypto_counts_as_one_sector_and_wait_skip_unchanged():
    held = [pos("BTC", market="crypto", sector=None, qty=0.001), pos("ETH", market="crypto", sector=None, qty=0.001)]
    out = apply_limits([sig(1, "SOL", 80, market="crypto", sector=None), sig(2, "X", 60, action="wait"),
                        sig(3, "Y", 40, action="skip", state=None)], held, SETTINGS)
    assert act(out, 1)["reasons"] == ["2 of 2 positions in Crypto"]
    assert act(out, 2)["action"] == "wait" and act(out, 3)["action"] == "skip"


def test_open_risk_floors_at_zero():
    assert open_risk([pos("A", entry=50, stop=55, qty=10), pos("B", entry=50, stop=45, qty=10)]) == 50.0


def test_wait_shows_the_blocking_reason_and_expires_too():
    s = sig(1, "ABSI", 67, action="wait")
    s["reasons"] = ["Market regime allows only reduced entries", "Score 67 below the Confirmed threshold (70)"]
    assert act(apply_limits([s], [], SETTINGS), 1)["reasons"] == ["Score 67 below the Confirmed threshold (70)"]
    s2 = {**s, "outcome": {"state": "open"}}
    assert act(apply_limits([s2], [], SETTINGS), 1)["action"] == "expired"



def test_second_setup_on_same_symbol_waits():
    a, b = sig(1, "ABSI", 80), sig(2, "ABSI", 72)
    out = apply_limits([a, b], [], SETTINGS)
    assert act(out, 1)["action"] == "buy"
    assert act(out, 2) == {"action": "wait", "qty": 0, "risk_amount": 0.0,
                           "reasons": ["Already buying ABSI from a higher-scored setup"]}



def test_shorts_allocate_with_risk_above_entry():
    s = {**sig(1, "SHRT", 80, action="short", entry=100.0, stop=105.0), "direction": "short"}
    out = apply_limits([s], [], SETTINGS)
    a = act(out, 1)
    assert a["action"] == "short" and a["qty"] > 0 and a["risk_amount"] > 0


def test_open_risk_short_positions():
    p = {**pos("S", entry=100, stop=105, qty=10), "direction": "short"}
    assert open_risk([p]) == 50.0
    assert open_risk([{**p, "stop": 95}]) == 0.0  # stop moved below entry = locked-in profit


def test_equal_scores_are_ranked_by_history_then_signal_id_not_by_input_order():
    one = [pos(f"P{i}", qty=1, sector=f"S{i}") for i in range(7)]       # one slot left
    a = {**sig(5, "A", 70), "odds_used": {"expectancy": 0.1}}
    b = {**sig(9, "B", 70), "odds_used": {"expectancy": 0.4}}
    for rows in ([a, b], [b, a]):
        out = apply_limits(rows, one, SETTINGS)
        assert act(out, 9)["action"] == "buy" and act(out, 5)["action"] == "wait"
    c, d = sig(3, "C", 70), sig(4, "D", 70)                           # no history: lower id first
    for rows in ([c, d], [d, c]):
        out = apply_limits(rows, one, SETTINGS)
        assert act(out, 3)["action"] == "buy" and act(out, 4)["action"] == "wait"


def test_buy_that_rounds_to_zero_shares_waits_and_uses_no_slot():
    tiny = {"capital": 100, "risk_pct": 1.0}                          # 1 $ risk / 5 $ per share → 0 shares
    out = apply_limits([sig(1, "A", 80), sig(2, "B", 75, entry=10.0, stop=9.5)], [pos(f"P{i}", qty=0.01, sector=f"S{i}") for i in range(7)], tiny)
    a = act(out, 1)
    assert a["action"] == "wait" and a["reasons"] == ["Size rounds to 0 shares at your capital and risk settings"]
    assert act(out, 2)["action"] == "buy"                              # the last slot went to B, not to A's 0 shares


def test_limit_message_separates_open_and_reserved_risk():
    # budget 600; 310 open; A reserves 12 × 20 = 240 → 50 left = 2 of B's 12 shares (< 25%) → B waits
    held = [pos("H", entry=50.0, stop=45.0, qty=62, sector="Energy")]
    out = apply_limits([sig(1, "A", 80, entry=100.0, stop=80.0), sig(2, "B", 70, entry=100.0, stop=80.0)], held,
                       {"capital": 10000, "risk_pct": 2.5})
    assert act(out, 1)["action"] == "buy"
    assert act(out, 2)["reasons"] == ["Portfolio limit: 3.1% of 6% risk already open + 2.4% reserved for "
                                      "higher-ranked BUYs today"]


def test_signals_given_in_after_are_allocated_after_todays():
    seven = [pos(f"P{i}", qty=1, sector=f"S{i}") for i in range(7)]   # one slot left
    today = [sig(1, "A", 60)]
    older = [sig(2, "OLD", 90)]
    out = apply_limits(today, seven, SETTINGS, after=older)
    assert act(out, 1)["action"] == "buy" and act(out, 2)["action"] == "wait"


# ---- every strategy has its own limits ----------------------------------------------------------------------
def test_each_strategy_counts_only_its_own_positions_and_uses_its_own_risk():
    from app.config import get_overrides, set_overrides
    base = get_overrides()
    set_overrides({**base, "strategies.pullback.risk.max_positions": 1, "strategies.pullback.risk.per_trade_pct": 0.5,
                   "strategies.high52.risk.per_trade_pct": 1.0})
    try:
        held = [{**pos("XOM"), "setup": "pullback"}]            # pullback is full (1 of 1)
        out = apply_limits([{**sig(1, "A", 80), "setup": "pullback"}, {**sig(2, "B", 70), "setup": "high52"}], held, SETTINGS)
    finally:
        set_overrides(base)
    a, b = act(out, 1), act(out, 2)
    assert a["action"] == "wait" and a["reasons"] == ["1 of 1 Trend pullback positions open"]
    assert b["action"] == "buy" and b["risk_amount"] == 100.0 and b["qty"] == 20   # high52: 1% of 10,000 / $5 risk


def test_a_strategys_open_risk_does_not_use_another_strategys_budget():
    from app.config import get_overrides, set_overrides
    base = get_overrides()
    set_overrides({**base, "strategies.high52.risk.max_open_risk_pct": 2.5, "strategies.high52.risk.per_trade_pct": 0.5,
                   "strategies.momentum_burst.risk.max_open_risk_pct": 2.5, "strategies.momentum_burst.risk.per_trade_pct": 0.5})
    try:
        held = [{**pos("XOM", entry=50, stop=45, qty=48), "setup": "momentum_burst"}]  # 240 = 2.4% of momentum burst's 2.5%
        out = apply_limits([{**sig(1, "A", 80), "setup": "high52"}, {**sig(2, "B", 70), "setup": "momentum_burst"}], held, SETTINGS)
    finally:
        set_overrides(base)
    assert act(out, 1)["action"] == "buy" and act(out, 1)["risk_amount"] == 50.0      # high52's budget is untouched
    assert act(out, 2)["action"] == "wait" and act(out, 2)["reasons"][0].startswith("Momentum burst limit:")


def test_the_same_stock_is_never_bought_twice_by_two_strategies():
    out = apply_limits([{**sig(1, "A", 80), "setup": "high52"}, {**sig(2, "A", 70), "setup": "pullback"}], [], SETTINGS)
    assert act(out, 1)["action"] == "buy" and act(out, 2)["action"] == "wait"
