"""The trial's clock. The scheduler calls `tick` every minute of the trading day; each decision happens once.

A decision that couldn't be made in time (app off, no fresh price) is written down as missed and never filled in later.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pandas as pd

from app.config import get_param
from app.engine import intraday
from app.engine.cryptobook import book as coins
from app.engine.cryptobook.simulate import BAND
from app.engine.trial import book
from app.engine.trial.broker import follow
from app.engine.trial.feed import COINS, FRESH_INDEX, LiveFeed, NoPrice
from app.engine.trial.flows import flow_position
from app.store import NY, BarStore, _nyse, is_split

log = logging.getLogger(__name__)
MEMBERS = ("intraday", "flows", "calm", "coins")
COST = {"intraday": 0.00005, "flows": 0.0001, "calm": 0.0005, "coins": 0.002}      # per side, as in the backtest
BORROW = 0.003                  # a year, for what is sold short
LATE = 4                        # minutes after which an intraday decision is missed; the ones before the close can wait until FLAT
BEFORE_CLOSE, FLAT, MARK = 10, 2, 5
COINS_UNTIL = 12                # UTC hour after which the coins' decision of the night is missed
COINS_EXPECTED = 45            # minutes after midnight UTC: until then the nightly run (00:15) is still bringing their prices, which is no news
INDEX, STOCK, BOND, CALM = "QQQ", "SPY", "IEF", "SVXY"


_said: set[tuple] = set()


def hours(day: date) -> tuple[int, int] | None:
    """Open and close of a trading day in minutes after midnight New York, or None."""
    s = _nyse().schedule(start_date=day, end_date=day)
    if s.empty:
        return None
    o, c = (s[x].iloc[0].tz_convert(NY) for x in ("market_open", "market_close"))
    return o.hour * 60 + o.minute, c.hour * 60 + c.minute


def slots(close: int) -> list[tuple[int, str]]:
    """The decisions of a trading day, (minute, name); short days simply end earlier."""
    out = [(m, f"intraday {m // 60}:{m % 60:02d}") for m in intraday.DECISIONS if m < close - FLAT]
    return [*out, (close - BEFORE_CLOSE, "flows"), (close - BEFORE_CLOSE, "calm")]


def daily_bill(store: BarStore) -> float:
    """What a T-bill fund earned per trading day over the last month."""
    b = store.load("stocks", "BIL")
    if b is None or len(b) < 22:
        return 0.0
    return max(float((b["close"].iloc[-1] / b["close"].iloc[-22]) ** (1 / 21) - 1), 0.0)


class Trial:
    def __init__(self, conn, store: BarStore, now: datetime, feed=None, broker=None):
        self.conn, self.store, self.now, self.feed, self.broker = conn, store, now, feed or LiveFeed(), broker
        self.ny = now.astimezone(NY)
        self.day, self.minute = self.ny.date(), self.ny.hour * 60 + self.ny.minute
        book.ready(conn)

    # -- decisions -------------------------------------------------------------------------------------------------

    def intraday(self, minute: int) -> dict:
        today, past = self.feed.today(INDEX, self.day), self.feed.past(INDEX, self.day)
        price = self.feed.quote(INDEX, self.now).price
        closes = [float(d["close"].iloc[-1]) for d in past]
        if today.empty:
            raise NoPrice(f"{INDEX}: no bars today")
        lv = intraday.levels(today, closes[-1], past[-intraday.DAYS:], minute)
        want = lv.position(intraday.price_at(today, minute) or price)
        have = book.units(self.conn, "intraday").get(INDEX, 0.0)
        # like the backtest: the size is set once a day, at the open; while a position runs it isn't resized
        full = intraday.size(closes, 1.0) * book.last_value(self.conn, "intraday") / float(today["open"].iloc[0])
        note = {"price": price, "upper": max(lv.upper, lv.vwap), "lower": min(lv.lower, lv.vwap), "vwap": lv.vwap, "position": want}
        if want != (have > 0) - (have < 0):
            self._to("intraday", INDEX, want * full, price, {1: "above its usual range", -1: "below its usual range", 0: "back inside its range"}[want])
        return note

    def flat(self, price: float | None = None) -> None:
        if book.units(self.conn, "intraday").get(INDEX, 0.0):
            self._to("intraday", INDEX, 0.0, price or self.feed.quote(INDEX, self.now).price, "the day is over")

    def flows(self) -> dict:
        q = {s: self.feed.quote(s, self.now).price for s in (STOCK, BOND)}
        pos = self.flow_target(q)
        value = book.equity(self.conn, "flows", q)
        why = f"funds must {'buy' if pos > 0 else 'sell'} stocks" if abs(pos) >= 0.005 else "funds are in balance"
        self._to("flows", STOCK, pos * value / q[STOCK], q[STOCK], why)
        self._to("flows", BOND, -pos * value / q[BOND], q[BOND], why)
        return {"position": pos, **q}

    def flow_target(self, q: dict[str, float]) -> float:
        """The position with today's prices standing in for today's closes. Dividends that the stored history doesn't have
        yet are taken off the older prices, so the day a fund pays isn't read as a loss."""
        c = {}
        for s in (STOCK, BOND):
            b = self.store.load("stocks", s)
            if b is None or len(b) < 260:
                raise NoPrice(f"{s}: no history yet")
            past = b["close"][b.index.date < self.day].iloc[-1500:]
            missing = [t.tz_localize(None) for t in _nyse().schedule(start_date=past.index[-1] + timedelta(days=1), end_date=self.day).index if t.date() < self.day]
            if len(missing) > 5:
                raise NoPrice(f"{s}: the stored prices end on {past.index[-1].date()}")
            c[s] = past
            for t in [*missing, pd.Timestamp(self.day)]:
                price = q[s] if t.date() == self.day else self.feed.close(s, t.date())
                kept = 1 - self.feed.dividend(s, t.date()) / float(c[s].iloc[-1])
                c[s] = pd.concat([c[s] * kept, pd.Series([price], [t])])
        d = pd.DataFrame(c).dropna()
        r = d.pct_change().dropna()
        month_end = self.day + timedelta(days=40)
        calendar = pd.DatetimeIndex(_nyse().schedule(start_date=self.day, end_date=month_end).index).tz_localize(None)
        return float(flow_position(r[STOCK], r[BOND], calendar=calendar).iloc[-1])

    def calm(self) -> dict:
        near, far = (self.feed.quote(s, self.now, FRESH_INDEX).price for s in ("^VIX", "^VIX3M"))
        price = self.feed.quote(CALM, self.now).price
        on, have = near < far, book.units(self.conn, "calm").get(CALM, 0.0)
        if on and not have:
            self._to("calm", CALM, book.equity(self.conn, "calm", {CALM: price}) * (1 - COST["calm"]) / price, price, "VIX below its 3-month level: calm")
        elif have and not on:
            self._to("calm", CALM, 0.0, price, "VIX above its 3-month level: stress")
        return {"vix": near, "vix3m": far, "price": price, "position": int(on)}

    def coins(self, last: date) -> dict:
        c = {}
        for s in COINS:
            b = self.store.load("crypto", s)
            if b is None or b.index[-1].date() < last or len(b) < 100:
                raise NoPrice(f"{s}: yesterday's price isn't here yet")
            c[s] = b["close"][b.index.date <= last]
        closes = pd.DataFrame(c)
        strength = coins.strengths(closes)
        target = coins.weights(strength, coins.vol_size(closes), closes.notna(), len(COINS)).iloc[-1]
        q = {s: self.feed.quote(s, self.now).price for s in COINS}
        value, held = book.equity(self.conn, "coins", q), book.units(self.conn, "coins")
        for s in COINS:
            now, want = held.get(s, 0.0) * q[s] / value, float(target[s])
            same = strength[s].iloc[-1] == strength[s].iloc[-2] and book.fills(self.conn, "coins")
            if same and now > 0 and want > 0 and abs(want - now) < BAND * want:
                continue
            self._to("coins", s, want * value / q[s], q[s], f"{round(strength[s].iloc[-1] * 9)} of 9 trends up")
        return {**{f"{s}_strength": float(strength[s].iloc[-1]) for s in COINS}, **{f"{s}_target": float(target[s]) for s in COINS}, **q}

    def _to(self, member: str, symbol: str, want: float, price: float, reason: str) -> None:
        have = book.units(self.conn, member).get(symbol, 0.0)
        book.trade(self.conn, self.now, self.day, member, symbol, want - have, price, COST[member], reason)

    # -- clock -----------------------------------------------------------------------------------------------------

    def _once(self, day: date, name: str, late: bool, decide: Callable[[], dict | None]) -> None:
        if book.slot_done(self.conn, day, name):
            return
        if late:
            book.finish(self.conn, self.now, day, name, "missed", {"why": "the app was off, or no fresh price came in time"})
            return
        try:
            note = decide()
        except NoPrice as e:
            self.conn.rollback()
            utc = self.now.astimezone(UTC)
            early = name == "coins" and utc.hour * 60 + utc.minute < COINS_EXPECTED
            if not early and (day, name, str(e)) not in _said:
                _said.add((day, name, str(e)))       # once, not every minute
                log.warning("live trial, %s: %s", name, e)
            return                                   # tried again next minute, until it is too late
        except Exception as e:  # noqa: BLE001 - one broken source must not stop the others
            self.conn.rollback()
            log.warning("live trial, %s failed: %s: %s", name, type(e).__name__, e)
            return
        book.finish(self.conn, self.now, day, name, "done", note or {})

    def tick(self) -> None:
        began = self.conn.execute("SELECT MIN(at) FROM trial_slots").fetchone()[0]
        if began is None:
            book.finish(self.conn, self.now, self.day, "start", "done", {})
            began = self.now.isoformat()
        began = datetime.fromisoformat(began)
        utc = self.now.astimezone(UTC)
        self._once(utc.date(), "coins", utc.hour >= COINS_UNTIL and utc.date() > began.date(), lambda: self.coins(utc.date() - timedelta(days=1)))
        self._close_days(began)
        h = hours(self.day)
        if h is None or self.minute < h[0]:
            return
        self._splits()
        for at, name in slots(h[1]):
            if self.minute < at or self._time(at) < began - timedelta(minutes=LATE):
                continue                             # not yet, or before the trial's first minute
            run = (lambda m=at: self.intraday(m)) if name.startswith("intraday") else getattr(self, name)
            last = min(at + LATE, h[1] - 1) if name.startswith("intraday") else h[1] - FLAT
            self._once(self.day, name, self.minute > last, run)
        if self.minute >= h[1] - FLAT:
            self._once(self.day, "flat", False, self.flat)
        if self.broker is not None and self.minute < h[1]:
            try:
                follow(self.conn, self.broker, self.now, self.day.isoformat())
            except Exception as e:  # noqa: BLE001 - the paper record doesn't depend on Alpaca
                self.conn.rollback()
                log.warning("live trial: Alpaca not followed: %s: %s", type(e).__name__, e)

    def _time(self, minute: int) -> datetime:
        return self.ny.replace(hour=minute // 60, minute=minute % 60, second=0, microsecond=0).astimezone(UTC)

    def _splits(self) -> None:
        """A split changes the number of shares, not their value (seen once a day, before anything trades). Only against
        the session just before: after a longer gap a big move could look like a split."""
        before = _nyse().schedule(start_date=self.day - timedelta(days=10), end_date=self.day - timedelta(days=1)).index[-1].date()
        last = self.conn.execute("SELECT marks FROM trial_days WHERE day = ?", (before.isoformat(),)).fetchall()
        if not last or book.slot_done(self.conn, self.day, "splits"):
            return
        marks = {s: p for r in last for s, p in json.loads(r["marks"]).items() if s not in COINS}
        try:
            for s, p in marks.items():
                before = self.feed.quote(s, self.now).before
                if before and is_split(p / before):
                    book.split(self.conn, self.day, s, round(p / before, 4))
                    log.info("live trial: %s split, units × %.4f", s, p / before)
        except NoPrice:
            self.conn.rollback()
            return
        book.finish(self.conn, self.now, self.day, "splits", "done", {})

    def _coin(self, symbol: str, day: date) -> float:
        """Now for today, the stored close for a day the app slept through."""
        b = self.store.load("crypto", symbol) if day < self.day else None
        if b is not None and (b.index.date == day).any():
            return float(b["close"][b.index.date == day].iloc[-1])
        return self.feed.quote(symbol, self.now).price

    def _close_days(self, began: datetime) -> None:
        """Value every finished session since the trial began, also the ones the app slept through."""
        have = {r[0] for r in self.conn.execute("SELECT DISTINCT day FROM trial_days")}
        for ts, row in _nyse().schedule(start_date=began.astimezone(NY).date(), end_date=self.day).iterrows():
            day = ts.date()
            if day.isoformat() in have or row["market_close"] <= began or self.now < row["market_close"].to_pydatetime() + timedelta(minutes=MARK):
                continue
            try:
                if book.units(self.conn, "intraday"):
                    self.flat(self.feed.close(INDEX, day))      # the feed was silent in the last two minutes
                held = {s for m in MEMBERS for s in book.units(self.conn, m)}
                px = {s: self._coin(s, day) if s in COINS else self.feed.close(s, day) for s in held}
                paid = {m: sum(n * self.feed.dividend(s, day) for s, n in book.units(self.conn, m, day).items() if s not in COINS)
                        for m in MEMBERS}
            except Exception as e:  # noqa: BLE001
                self.conn.rollback()
                log.warning("live trial: %s not valued yet: %s", day, e)
                return
            for m in MEMBERS:
                book.mark(self.conn, day, m, px, daily_bill(self.store), BORROW, paid[m])
            self.conn.commit()


def tick(conn, store: BarStore, now: datetime | None = None, feed=None) -> None:
    from app.alpaca import client_from_settings
    broker = client_from_settings() if get_param("alpaca.trial") else None
    Trial(conn, store, now or datetime.now(UTC), feed, broker).tick()
