import pytest

from app.config import set_overrides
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


@pytest.fixture
def no_cash_check():
    """For the risk-limit tests: their made-up positions are larger than the free cash, which is tested separately."""
    set_overrides({"account.cash_check": False})
    yield
    set_overrides({})


def act(rows, sid):
    return next(r for r in rows if r["id"] == sid)["action_now"]


def test_expired_after_trigger_window_or_triggered():
    out = apply_limits([sig(1, "A", 80, state="not_triggered"), sig(2, "B", 80, state="open"), sig(3, "C", 80)], [], SETTINGS)
    assert act(out, 1)["action"] == "expired" and act(out, 2)["action"] == "expired"
    assert act(out, 3) == {"action": "buy", "qty": 20, "risk_amount": 100.0, "reasons": []}


def test_already_holding_becomes_wait():
    out = apply_limits([sig(1, "ABSI", 80)], [pos("ABSI")], SETTINGS)
    assert act(out, 1)["action"] == "wait" and act(out, 1)["reasons"] == ["Already holding ABSI"]


@pytest.mark.usefixtures("no_cash_check")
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
    assert a["action"] == "wait" and a["reasons"][0].startswith("Size rounds to 0 shares at your capital and risk settings")
    assert act(out, 2)["action"] == "buy"                              # the last slot went to B, not to A's 0 shares


@pytest.mark.usefixtures("no_cash_check")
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


@pytest.mark.usefixtures("no_cash_check")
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


# --- earnings guard (2026-12-10): re-checked every time the actions are read ---------------------------------
from datetime import date  # noqa: E402

MON = date(2026, 12, 7)   # Mon Dec 7 2026; Fri Dec 11; Mon Dec 14 … Fri Dec 18; Mon Dec 21


HALF_PCT = {f"strategies.{s}.risk.per_trade_pct": 0.5 for s in ("pullback", "high52", "momentum_burst")}   # round numbers: 10 shares a BUY


def esig(id_, symbol, earnings, action="buy", setup="pullback", market="stocks", score=80, sector="Technology"):
    s = sig(id_, symbol, score, action=action, market=market)
    s["setup"] = setup
    s["context"] = {"sector": sector, "earnings_date": earnings}
    return s


def test_earnings_soon_skips_a_buy_even_if_the_signal_was_fine_when_found():
    out = apply_limits([esig(1, "A", "2026-12-10")], [], SETTINGS, today=MON)        # 3 trading days away
    a = act(out, 1)
    assert a["action"] == "skip" and a["qty"] == 0
    assert a["reasons"] == ["Earnings on Thu Dec 10 (in 3 trading days): a report gap can jump over the stop"]


def test_earnings_within_the_holding_period_halves_the_size():
    set_overrides(HALF_PCT)
    full = act(apply_limits([esig(1, "A", None)], [], SETTINGS, today=MON), 1)
    half = act(apply_limits([esig(1, "A", "2026-12-17")], [], SETTINGS, today=MON), 1)  # 8 trading days away
    assert full["action"] == "buy" and half["action"] == "buy_half"
    assert half["qty"] == full["qty"] // 2 and half["risk_amount"] == full["risk_amount"] / 2
    assert half["reasons"][0] == ("Half size: earnings on Thu Dec 17 (in 8 trading days), "
                                  "likely while you still hold it")


def test_far_or_past_earnings_crypto_and_switched_off_change_nothing():
    far = act(apply_limits([esig(1, "A", "2027-01-28")], [], SETTINGS, today=MON), 1)
    past = act(apply_limits([esig(2, "B", "2026-12-03")], [], SETTINGS, today=MON), 2)
    coin = act(apply_limits([esig(3, "SOL", "2026-12-08", market="crypto", setup="high52")], [], SETTINGS, today=MON), 3)
    assert far["action"] == past["action"] == coin["action"] == "buy"
    from app.config import set_overrides
    set_overrides({"strategies.pullback.earnings.skip_days": 0, "strategies.pullback.earnings.half_days": 0})
    try:
        off = act(apply_limits([esig(4, "C", "2026-12-08")], [], SETTINGS, today=MON), 4)
        other = act(apply_limits([esig(5, "D", "2026-12-08", setup="high52")], [], SETTINGS, today=MON), 5)
    finally:
        set_overrides({})
    assert off["action"] == "buy"            # pullback's guard is off …
    assert other["action"] == "skip"         # … the other strategies keep their own


def test_a_waiting_order_shows_what_earnings_will_do():
    out = apply_limits([esig(1, "A", "2026-12-08", action="wait"), esig(2, "B", "2026-12-17", action="wait")],
                       [], SETTINGS, today=MON)
    assert act(out, 1)["action"] == "skip"
    w = act(out, 2)
    assert w["action"] == "wait" and any(r.startswith("Half size: earnings on Thu Dec 17") for r in w["reasons"])


def test_reduced_regime_and_earnings_halve_twice_and_a_skipped_buy_takes_no_budget():
    s = esig(1, "A", "2026-12-17", action="buy_half")
    base = act(apply_limits([esig(1, "A", None, action="buy_half")], [], SETTINGS, today=MON), 1)
    both = act(apply_limits([s], [], SETTINGS, today=MON), 1)
    assert both["action"] == "buy_half" and both["qty"] == base["qty"] // 2
    out = apply_limits([esig(1, "A", "2026-12-08", score=90), esig(2, "B", None, score=70)],
                       [{**pos(f"P{i}", qty=1, sector=f"S{i}"), "setup": "pullback"} for i in range(3)], SETTINGS,
                       today=MON)
    assert act(out, 1)["action"] == "skip" and act(out, 2)["action"] == "buy"   # the last slot goes to B


# --- one cash budget across all strategies (design 2026-12-12, U1) ---------------------------------------------

PF_OFF = {"strategies.momentum_portfolio.enabled": False, "strategies.core_book.enabled": False,
          "strategies.crypto_trend.enabled": False}


def test_portfolios_reserve_their_share_and_a_buy_is_cut_to_the_free_cash():
    from app.engine.actions import free_cash, portfolio_reserve_pct
    assert portfolio_reserve_pct() == 50.0                         # stock momentum is off by default (2026-12-13)
    set_overrides({**HALF_PCT, "strategies.momentum_portfolio.markets.stocks": True})
    assert portfolio_reserve_pct() == 75.0                         # momentum 25 + 10, trend 30, fast crypto 10
    set_overrides(PF_OFF)
    try:
        assert portfolio_reserve_pct() == 0.0
    finally:
        set_overrides({**HALF_PCT, "strategies.momentum_portfolio.markets.stocks": True, })
    set_overrides({**HALF_PCT, "strategies.momentum_portfolio.markets.stocks": True})
    held = [pos("XOM", entry=50, stop=45, qty=10)]                 # $500 of open position value
    assert free_cash(held, 10000) == 10000 - 7500 - 500
    # entry 100, stop 95, 0.5% risk of 10,000 → 10 shares = $1,000 each; free cash $2,000 → the third BUY is cut to 0
    out = apply_limits([esig(1, "A", None, score=90, sector="S1"), esig(2, "B", None, score=80, sector="S2"),
                        esig(3, "C", None, score=70, sector="S3")],
                       held, SETTINGS, today=MON)
    a, b, c = act(out, 1), act(out, 2), act(out, 3)
    assert a["action"] == "buy" and b["action"] == "buy" and c["action"] == "wait"
    assert c["reasons"][0].startswith("Not enough free cash: $0 left of $10,000")


def test_a_buy_bigger_than_the_free_cash_is_resized_and_the_check_can_be_switched_off():
    set_overrides({**HALF_PCT, "strategies.momentum_portfolio.markets.stocks": True, "strategies.core_book.capital_pct": 70})  # 25 + 10 + 70 + 10 = 115%: nothing left
    try:
        assert act(apply_limits([esig(1, "A", None)], [], SETTINGS, today=MON), 1)["action"] == "wait"
        set_overrides({**HALF_PCT, "strategies.momentum_portfolio.markets.stocks": True, "strategies.core_book.capital_pct": 70, "account.reserve_portfolios": False})
        assert act(apply_limits([esig(1, "A", None)], [], SETTINGS, today=MON), 1)["action"] == "buy"
    finally:
        set_overrides({**HALF_PCT, "strategies.momentum_portfolio.markets.stocks": True, })
    set_overrides({**HALF_PCT, "strategies.momentum_portfolio.markets.stocks": True, "strategies.core_book.capital_pct": 49.5})   # 94.5% reserved → $550 free: 10 shares → 5
    try:
        out = act(apply_limits([esig(1, "A", None)], [], SETTINGS, today=MON), 1)
    finally:
        set_overrides({**HALF_PCT, "strategies.momentum_portfolio.markets.stocks": True, })
    assert out["action"] == "buy" and out["qty"] == 5 and out["reasons"][-1].startswith("Size cut to the free cash")
    set_overrides({**HALF_PCT, "strategies.momentum_portfolio.markets.stocks": True, "account.cash_check": False, "strategies.core_book.capital_pct": 95})
    try:
        assert act(apply_limits([esig(1, "A", None)], [], SETTINGS, today=MON), 1)["action"] == "buy"
    finally:
        set_overrides({**HALF_PCT, "strategies.momentum_portfolio.markets.stocks": True, })


def test_a_paused_strategy_waits_with_the_health_reason_and_others_still_buy():
    reason = "Paused by the health check: live −0.40R per trade over 40 trades vs +0.05R in the backtest"
    out = apply_limits([esig(1, "A", None, sector="S1"), esig(2, "B", None, setup="high52", sector="S2")], [], SETTINGS,
                       today=MON, paused={("pullback", "stocks"): reason})
    assert act(out, 1) == {"action": "wait", "qty": 0, "risk_amount": 0.0, "reasons": [reason]}
    assert act(out, 2)["action"] == "buy"


def test_the_crypto_cap_cuts_crypto_buys_after_the_crypto_portfolios_and_never_touches_stocks():
    from app.engine.actions import crypto_portfolio_pct
    # crypto momentum 10% + fast crypto trend 10% + the Core book's usual coins 30% × 3.3% ≈ 21% reserved
    assert crypto_portfolio_pct() == pytest.approx(20.99)
    set_overrides({**HALF_PCT, "account.crypto_cap": True, "account.crypto_cap_pct": 30, "account.cash_check": False})
    try:
        coins = [esig(i, f"C{i}", None, market="crypto", setup="momentum_burst", sector=None, score=90 - i) for i in (1, 2)]
        out = apply_limits([*coins, esig(3, "S", None, sector="S3")], [], SETTINGS, today=MON)
        # room: 30% − 21% ≈ $901 of $10,000; each coin BUY is 10 units × $100 = $1,000 → cut to 9; the second waits
        assert act(out, 1)["action"] == "buy" and act(out, 1)["qty"] == pytest.approx(9.0, abs=0.02)
        assert act(out, 1)["reasons"][-1].startswith("Size cut to the crypto cap")
        assert act(out, 2)["action"] == "wait" and act(out, 2)["reasons"][0].startswith("Crypto cap: $0 of room left")
        assert act(out, 3)["action"] == "buy" and act(out, 3)["qty"] == 10              # stocks untouched
    finally:
        set_overrides({})


def test_fractional_shares_let_a_small_account_buy_an_expensive_stock():
    from app.engine.plan import size_position
    pricey = {**esig(1, "A", None), "entry": 1000.0, "stop": 900.0}                # $25 of risk ÷ $100 a share
    out = act(apply_limits([pricey], [], SETTINGS, today=MON), 1)
    assert out["action"] == "wait" and "turn on Fractional shares" in out["reasons"][0]
    set_overrides({"account.fractional_shares": True})
    out = act(apply_limits([pricey], [], SETTINGS, today=MON), 1)
    assert out["action"] == "buy" and out["qty"] == 0.25 and out["risk_amount"] == 25.0
    assert size_position(100, 93, 10000, 0.25, 100, "stocks")[0] == 3.571          # rounded down, never above the risk
