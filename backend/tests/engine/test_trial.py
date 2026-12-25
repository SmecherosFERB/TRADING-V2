"""The live trial: the clock, the paper book, and that live decisions are the backtest's decisions."""
import json
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from app import db
from app.engine import intraday as it
from app.engine.trial import book, broker, record
from app.engine.trial.engine import NY, Trial, hours, slots
from app.engine.trial.feed import NoPrice, Quote, bars_of
from app.engine.trial.flows import flow_position, month_place
from app.store import BarStore, _nyse
from scripts.intraday_lab import backtest
from tests.engine.test_intraday import bars


class Fake:
    """Prices by symbol; for QQQ the minute bars seen so far."""

    def __init__(self, minutes=None, **px):
        self.minutes, self.px, self.now, self.closes, self.paid = minutes, px, None, {}, {}

    def quote(self, symbol, now, max_age=0):
        if symbol == "QQQ" and self.minutes is not None:
            ny = now.astimezone(NY)
            d = self.minutes[self.minutes.index.date == ny.date()]
            m = ny.hour * 60 + ny.minute
            seen = d[it.minute_of(d.index) == m]
            return Quote(float(d["close"].iloc[-1] if m >= 958 else seen["open"].iloc[0]), now, None)   # the close at the end
        p = self.px.get(symbol)
        if p is None:
            raise NoPrice(symbol)
        return p if isinstance(p, Quote) else Quote(p, now, None)

    def today(self, symbol, day):
        d = self.minutes[self.minutes.index.date == day]
        ny = self.now.astimezone(NY)
        return d[it.minute_of(d.index) < ny.hour * 60 + ny.minute]

    def past(self, symbol, day, sessions=15):
        d = self.minutes[self.minutes.index.date < day]
        half = d.resample("30min").agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
        return [x for _, x in half.groupby(half.index.date)][-sessions:]

    def dividend(self, symbol, day):
        return self.paid.get((symbol, day), 0.0)

    def close(self, symbol, day):
        return self.closes.get(symbol, self.px.get(symbol, 100.0))


@pytest.fixture
def world(tmp_path):
    return db.connect(tmp_path / "t.db"), BarStore(tmp_path / "bars")


def at(day: date, hm: str) -> datetime:
    return datetime.fromisoformat(f"{day}T{hm}:05").replace(tzinfo=NY).astimezone(UTC)


def go(world, feed, day, hm):
    feed.now = at(day, hm)
    Trial(*world, feed.now, feed).tick()


def test_live_intraday_trades_earn_what_the_backtest_says(world):
    b = bars(24)
    days = sorted(set(b.index.date))
    lab = backtest(b, max_size=1.0, cost=0.00005)["ret"]
    feed = Fake(b)
    for d in days[15:]:
        for m in [*it.DECISIONS, 958, 966]:
            go(world, feed, d, f"{m // 60:02d}:{m % 60:02d}")
    v = book.values(world[0])["intraday"]
    live = v / v.shift(1).fillna(book.START) - 1
    assert len(live) == len(days) - 15 and book.units(world[0], "intraday") == {}
    assert (lab != 0).sum() > 4
    np.testing.assert_allclose(live.to_numpy(), lab.to_numpy()[-len(live):], atol=1e-12)


def test_the_flow_position_known_live_is_the_one_in_the_full_history(world):
    rng, idx = np.random.default_rng(1), pd.DatetimeIndex(_nyse().schedule(start_date="2024-01-02", end_date="2026-12-31").index).tz_localize(None)
    r = pd.DataFrame({"SPY": rng.normal(4e-4, 0.011, len(idx)), "IEF": rng.normal(1e-4, 0.004, len(idx))}, idx)
    c = 100 * (1 + r).cumprod()
    c.iloc[0] = 100
    r = c.pct_change().dropna()
    full = flow_position(r["SPY"], r["IEF"])
    for d in ("2026-10-23", "2026-10-26", "2026-10-30", "2026-11-02", "2026-11-03", "2026-12-24", "2026-12-31"):
        for s in c:
            past = c[s][:d].iloc[:-1]
            world[1].save("stocks", s, pd.DataFrame({k: past for k in ("open", "high", "low", "close")} | {"volume": 1.0}))
        t = Trial(*world, at(date.fromisoformat(d), "12:50"), Fake())
        assert t.flow_target(dict(c.loc[d])) == pytest.approx(full[d], abs=1e-9), d


def test_todays_dividend_counts_in_the_flow_position(world):
    """The stored history gets a dividend only after the close; ten minutes before it the drop still looks like a loss."""
    idx = pd.DatetimeIndex(_nyse().schedule(start_date="2025-06-02", end_date="2026-12-23").index).tz_localize(None)
    rng = np.random.default_rng(2)
    c = pd.DataFrame({s: 100 * np.cumprod(1 + rng.normal(0, v, len(idx))) for s, v in (("SPY", 0.01), ("IEF", 0.004))}, idx)
    for s in c:
        past = c[s].iloc[:-1]
        world[1].save("stocks", s, pd.DataFrame({k: past for k in ("open", "high", "low", "close")} | {"volume": 1.0}))
    day, now = idx[-1].date(), dict(c.iloc[-1])
    plain = Trial(*world, at(day, "15:50"), Fake()).flow_target(now)
    paid = Fake()
    paid.paid[("IEF", day)] = 0.5
    got = Trial(*world, at(day, "15:50"), paid).flow_target(now | {"IEF": now["IEF"] - 0.5 * now["IEF"] / c["IEF"].iloc[-2]})
    ex = now["IEF"] - 0.5 * now["IEF"] / c["IEF"].iloc[-2]
    before = c["IEF"].iloc[-2]
    assert ex / (before - 0.5) == pytest.approx(now["IEF"] / before)            # the same total return
    assert got == pytest.approx(plain, abs=1e-12)


def test_places_in_the_month():
    left, first = month_place(pd.DatetimeIndex(["2026-12-22", "2026-12-23"]), pd.bdate_range("2026-12-01", "2026-12-31"))
    assert list(left) == [8, 7] and list(first) == [16, 17]


def test_flows_are_dollar_neutral_and_a_missed_decision_is_not_made_up_for(world):
    conn, store = world
    idx = pd.bdate_range(end="2026-12-21", periods=300)
    for s, drift in (("SPY", 0.003), ("IEF", 0.0)):
        c = pd.Series(100 * (1 + drift) ** np.arange(300), idx)
        store.save("stocks", s, pd.DataFrame({k: c for k in ("open", "high", "low", "close")} | {"volume": 1.0}))
    day, feed = date(2026, 12, 22), Fake(SPY=250.0, IEF=100.0, SVXY=50.0, **{"^VIX": 15.0, "^VIX3M": 18.0})
    go(world, feed, day, "15:50")
    u = book.units(conn, "flows")
    assert u["SPY"] < 0 < u["IEF"] and u["SPY"] * 250 == pytest.approx(-u["IEF"] * 100)          # stocks won: funds sell them
    assert book.units(conn, "calm")["SVXY"] == pytest.approx(10000 * 0.9995 / 50)
    go(world, feed, day, "16:06")
    assert set(book.values(conn).columns) == {"intraday", "flows", "calm", "coins"}
    n = len(book.fills(conn))
    go(world, feed, date(2026, 12, 23), "15:59")                                                  # after the last minute for it
    assert len(book.fills(conn)) == n
    rows = {r["slot"]: r["status"] for r in conn.execute("SELECT * FROM trial_slots WHERE day = '2026-12-23'")}
    assert rows["flows"] == rows["calm"] == rows["intraday 10:00"] == "missed"


def test_a_silent_source_is_asked_again_until_two_minutes_before_the_close(world):
    feed, day = Fake(SVXY=50.0, **{"^VIX": 15.0}), date(2026, 12, 22)
    go(world, feed, day, "15:50")
    assert book.units(world[0], "calm") == {}
    feed.px["^VIX3M"] = 18.0
    go(world, feed, day, "15:58")
    assert book.units(world[0], "calm")["SVXY"] > 0


def test_the_first_day_doesnt_count_what_came_before_the_trial(world):
    feed = Fake(SVXY=50.0, **{"^VIX": 15.0, "^VIX3M": 18.0})
    go(world, feed, date(2026, 12, 22), "15:52")
    assert world[0].execute("SELECT COUNT(*) FROM trial_slots WHERE status = 'missed'").fetchone()[0] == 0


def test_stress_sells_the_calm_position_and_a_split_keeps_its_value(world):
    conn, day = world[0], date(2026, 12, 21)
    feed = Fake(SVXY=50.0, **{"^VIX": 15.0, "^VIX3M": 18.0})
    go(world, feed, day, "15:50")
    go(world, feed, day, "16:06")
    feed.px |= {"SVXY": Quote(25.5, at(day, "16:00"), 25.0)}                                     # 2 for 1: yesterday's 50 is now 25
    go(world, feed, day + timedelta(days=1), "10:00")
    assert book.units(conn, "calm")["SVXY"] == pytest.approx(2 * 10000 * 0.9995 / 50)
    feed.px |= {"^VIX": 25.0}
    go(world, feed, day + timedelta(days=1), "15:50")
    assert book.units(conn, "calm") == {}
    assert book.cash(conn, "calm") == pytest.approx(9995 * 1.02 * 0.9995 + 0.0025, abs=0.01)


def test_a_dividend_goes_to_who_held_it_overnight(world):
    conn, store = world
    idx = pd.bdate_range(end="2026-12-18", periods=300)
    for s, drift in (("SPY", 0.003), ("IEF", 0.0)):
        c = pd.Series(100 * (1 + drift) ** np.arange(300), idx)
        store.save("stocks", s, pd.DataFrame({k: c for k in ("open", "high", "low", "close")} | {"volume": 1.0}))
    day, feed = date(2026, 12, 21), Fake(SPY=250.0, IEF=100.0)
    feed.paid = {("SPY", day): 5.0, ("SPY", date(2026, 12, 22)): 1.0}
    for d in (day, date(2026, 12, 22)):
        go(world, feed, d, "15:50")
        if d == day:
            n = book.units(conn, "flows")["SPY"]
        go(world, feed, d, "16:06")
    first, second = (r[0] for r in conn.execute("SELECT interest FROM trial_days WHERE member = 'flows' ORDER BY day"))
    assert n < 0 and first > -0.1 and second == pytest.approx(n + first, abs=0.1)     # bought after the first; owes the second


def test_short_days_end_early():
    o, c = hours(date(2026, 12, 24))
    assert (o, c) == (570, 780) and hours(date(2026, 12, 25)) is None
    names = [n for _, n in slots(c)]
    assert names[0] == "intraday 10:00" and "intraday 12:30" in names and "intraday 13:00" not in names
    assert (770, "flows") in slots(c)


def test_coins_trade_once_a_day_after_their_day_is_in(world, caplog):
    conn, store = world
    up = pd.Series(100 * 1.01 ** np.arange(500), pd.date_range(end="2026-12-22", periods=500))
    down = pd.Series(100 * 0.99 ** np.arange(500), up.index)
    save = lambda s, c: store.save("crypto", s, pd.DataFrame({k: c for k in ("open", "high", "low", "close")} | {"volume": 1.0}))  # noqa: E731
    save("BTC", up[:-1])
    save("ETH", down)
    feed, noon = Fake(BTC=float(up.iloc[-1]), ETH=1.0), datetime(2026, 12, 23, 0, 27, tzinfo=UTC)
    Trial(conn, store, noon, feed).tick()
    assert book.fills(conn) == [] and "isn't here yet" not in caplog.text                         # yesterday isn't here yet, as every night
    Trial(conn, store, noon + timedelta(minutes=20), feed).tick()
    assert book.fills(conn) == [] and "isn't here yet" in caplog.text                             # but now it should be
    save("BTC", up)
    Trial(conn, store, noon, feed).tick()
    Trial(conn, store, noon + timedelta(minutes=40), feed).tick()
    f = book.fills(conn)
    assert [x["symbol"] for x in f] == ["BTC"] and "9 of 9" in f[0]["reason"]
    assert f[0]["units"] * f[0]["price"] == pytest.approx(10000)                                    # half × 200%, capped at all of it


def test_together_uses_the_starting_shares_then_the_live_volatility():
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-02", periods=200)]
    rng = np.random.default_rng(0)
    v = pd.DataFrame({m: 10000 * (1 + rng.normal(0, s, 200)).cumprod() for m, s in
                      (("calm", 0.02), ("coins", 0.01), ("flows", 0.005), ("intraday", 0.005))}, days)
    early, w0 = record.together(v.iloc[:1])
    assert early.iloc[0] - 1 == pytest.approx(sum(record.SHARES[m] * (v[m].iloc[0] / 10000 - 1) for m in v))
    _, w = record.together(v)
    assert w["flows"] > w["coins"] > w["calm"] and sum(w.values()) == pytest.approx(1, abs=1e-3)


def test_the_page_gets_everything_it_shows(world):
    feed = Fake(SVXY=50.0, **{"^VIX": 15.0, "^VIX3M": 18.0})
    day = date(2026, 12, 22)
    empty = record.summary(*world, at(day, "11:00"), {})
    assert empty["started_on"] is None and empty["stats"] is None and empty["clock"]["next"].startswith("2026-12-22T11:30")
    go(world, feed, day, "15:50")
    go(world, feed, day, "16:06")
    s = record.summary(*world, at(day, "18:00"), {"SVXY": 55.0})
    calm = next(m for m in s["members"] if m["id"] == "calm")
    assert calm["holdings"][0]["symbol"] == "SVXY" and calm["return"] == pytest.approx(0.0995, abs=1e-3)
    assert s["judged_on"] == "2027-12-22" and s["days"] == 1 and s["clock"] == {"open": False, "next": None}
    assert s["trades"][0]["member"] == "Calm markets" and s["decisions"]["missed"] == 1       # flows had no price history


def test_bars_skip_minutes_without_trades():
    d = bars_of({"timestamp": [1766500200, 1766500260], "indicators": {"quote": [{k: [1.0, None] for k in ("open", "high", "low", "close", "volume")}]}})
    assert len(d) == 1 and str(d.index.tz) == "America/New_York"


class Paper:
    """An Alpaca that fills at once, two cents worse, and refuses an order that would turn a long into a short."""

    def __init__(self):
        self.orders, self.have, self.lose = {}, 0, False

    def submit(self, o):
        from app.alpaca import AlpacaError
        n = int(o["qty"]) * (1 if o["side"] == "buy" else -1)
        if self.have * (self.have + n) < 0:
            raise AlpacaError(403, "insufficient qty available")
        if self.lose:
            raise ConnectionError
        self.have += n
        self.orders[o["client_order_id"]] = {"status": "filled", "filled_qty": o["qty"], "filled_avg_price": str(100.02 if n > 0 else 99.98)}

    def order_by_client_id(self, i):
        from app.alpaca import AlpacaError
        if i not in self.orders:
            raise AlpacaError(404, "order not found")
        return self.orders[i]


def test_the_paper_account_follows_the_trial_and_its_costs_are_measured(world):
    conn, now, paper = world[0], at(date(2026, 12, 22), "10:00"), Paper()
    book.ready(conn)

    def hold(n):
        book.trade(conn, now, date(2026, 12, 22), "intraday", "QQQ", n - book.units(conn, "intraday").get("QQQ", 0.0), 100.0, 0, "x")
        broker.follow(conn, paper, now, "2026-12-22", wait=0)

    hold(14.7)
    assert paper.have == 14
    hold(-14.7)
    assert paper.have == -14 and len(paper.orders) == 3                    # closed first, then sold short
    paper.lose = True
    with pytest.raises(ConnectionError):
        hold(0)
    paper.lose = False
    broker.follow(conn, paper, now, "2026-12-22", wait=0)                    # looked up, not there, sent again
    assert paper.have == 0 == broker.held(conn)
    r = broker.report(conn, True)
    assert r["trades"] == 4 and r["slippage"] == pytest.approx(0.0002) and r["error"] is None


def test_after_a_gap_a_crash_is_not_taken_for_a_split_and_coins_keep_their_own_days(world):
    conn, store = world
    feed = Fake(SVXY=50.0, BTC=100.0, ETH=1.0, **{"^VIX": 15.0, "^VIX3M": 18.0})
    up = pd.Series(np.linspace(50, 100, 500), pd.date_range(end="2026-12-18", periods=500))
    for s in ("BTC", "ETH"):
        store.save("crypto", s, pd.DataFrame({k: up for k in ("open", "high", "low", "close")} | {"volume": 1.0}))
    go(world, feed, date(2026, 12, 17), "15:50")
    n = book.units(conn, "calm")["SVXY"]
    go(world, feed, date(2026, 12, 17), "16:06")
    feed.px |= {"SVXY": Quote(30.0, at(date(2026, 12, 21), "10:00"), 30.0), "BTC": 400.0}            # the app was off on Friday
    feed.closes = {"SVXY": 30.0}
    go(world, feed, date(2026, 12, 21), "10:00")
    assert book.units(conn, "calm")["SVXY"] == n
    marks = json.loads(conn.execute("SELECT marks FROM trial_days WHERE day = '2026-12-18' AND member = 'coins'").fetchone()[0])
    assert marks.get("BTC", 100.0) == 100.0


def test_a_night_without_the_app_is_a_missed_coin_decision(world):
    feed = Fake(BTC=1.0, ETH=1.0)
    Trial(*world, datetime(2026, 12, 21, 20, 0, tzinfo=UTC), feed).tick()
    Trial(*world, datetime(2026, 12, 22, 13, 0, tzinfo=UTC), feed).tick()
    got = {(r["day"], r["slot"]): r["status"] for r in world[0].execute("SELECT * FROM trial_slots")}
    assert got[("2026-12-22", "coins")] == "missed" and ("2026-12-21", "coins") not in got
