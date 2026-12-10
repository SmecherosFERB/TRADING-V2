from datetime import date

import pandas as pd

from app.engine.account import account_curve


def _closes(start: str, values: list[float], freq: str = "B") -> pd.Series:
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq=freq).date)


def _pos(pid, opened, entry, qty, status="open", exit_price=None, closed_at=None, direction="long", market="stocks"):
    return {"id": pid, "market": market, "opened_at": opened, "entry": entry, "qty": qty, "status": status,
            "exit_price": exit_price, "closed_at": closed_at, "direction": direction}


def test_no_positions_is_just_the_capital():
    c = account_curve([], {}, 10000.0)
    assert c["points"] == [] and c["value"] == 10000.0 and c["change_day"] == 0.0 and c["since"] is None


def test_value_each_day_is_capital_plus_realised_plus_open_profit():
    # Mon 2026-11-02 … Fri 2026-11-06
    a = _pos(1, "2026-11-02", 100.0, 10)                                       # open, marked to market
    b = _pos(2, "2026-11-03", 50.0, 20, "closed", 55.0, "2026-11-05")           # +100 realised on Thu
    bars = {1: _closes("2026-11-02", [100, 102, 101, 105, 110]),
            2: _closes("2026-11-02", [50, 50, 52, 55, 60])}
    c = account_curve([a, b], bars, 10000.0)
    vals = {p["d"]: p["v"] for p in c["points"]}
    assert list(vals) == ["2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06"]
    assert vals["2026-11-02"] == 10000.0
    assert vals["2026-11-03"] == 10000.0 + 20 + 0          # a +2×10, b bought at 50, closes 50
    assert vals["2026-11-04"] == 10000.0 + 10 + 40         # a +1×10, b +2×20
    assert vals["2026-11-05"] == 10000.0 + 50 + 100        # b sold at 55 that day: realised
    assert vals["2026-11-06"] == 10000.0 + 100 + 100       # b's later price no longer counts
    assert c["value"] == 10200.0 and c["change_day"] == 50.0
    assert c["open_pnl"] == 100.0 and c["realized_pnl"] == 100.0 and c["total_pnl"] == 200.0
    assert c["since"] == "2026-11-02"


def test_short_positions_gain_when_price_falls_and_missing_prices_use_entry():
    s = _pos(1, "2026-11-02", 100.0, 5, direction="short")
    c = account_curve([s], {1: _closes("2026-11-02", [100, 90])}, 1000.0)
    assert [p["v"] for p in c["points"]] == [1000.0, 1050.0]
    lone = _pos(2, "2026-11-02", 20.0, 3)
    c2 = account_curve([lone], {}, 1000.0)                  # no stored prices yet: worth what was paid
    assert c2["value"] == 1000.0 and c2["points"][0]["d"] == "2026-11-02"


def test_today_change_is_against_the_previous_point_and_dates_stop_at_today():
    a = _pos(1, "2026-11-02", 10.0, 100)
    c = account_curve([a], {1: _closes("2026-11-02", [10, 11, 12])}, 5000.0, today=date(2026, 11, 3))
    assert [p["d"] for p in c["points"]] == ["2026-11-02", "2026-11-03"]
    assert c["change_day"] == 100.0 and round(c["change_day_pct"], 4) == round(100 / 5000 * 100, 4)


def test_each_position_shows_what_it_added_on_the_last_day_and_in_total():
    a = {**_pos(1, "2026-11-02", 100.0, 10), "symbol": "AAA"}
    b = {**_pos(2, "2026-11-03", 50.0, 20, "closed", 55.0, "2026-11-05"), "symbol": "BBB"}
    c = {**_pos(3, "2026-11-02", 30.0, 10), "symbol": "CCC"}
    bars = {1: _closes("2026-11-02", [100, 102, 101, 105, 110]),
            2: _closes("2026-11-02", [50, 50, 52, 55, 60]),
            3: _closes("2026-11-02", [30, 30, 30, 31, 29])}
    out = account_curve([a, b, c], bars, 10000.0)
    by = {x["symbol"]: x for x in out["contributions"]}
    assert by["AAA"] == {"id": 1, "symbol": "AAA", "market": "stocks", "status": "open", "day_change": 50.0, "total": 100.0}
    assert by["BBB"]["day_change"] == 0.0 and by["BBB"]["total"] == 100.0 and by["BBB"]["status"] == "closed"
    assert by["CCC"]["day_change"] == -20.0 and by["CCC"]["total"] == -10.0
    assert sum(x["day_change"] for x in out["contributions"]) == out["change_day"]
    assert [x["symbol"] for x in out["contributions"]] == ["AAA", "CCC", "BBB"]   # biggest move on the last day first
