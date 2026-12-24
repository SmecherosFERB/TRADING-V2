"""Does the live trial trade as its backtest did? The app's own `Trial` class, fed with past prices day by day, against the labs.

Usage: uv run python scripts/trial_replay.py --prices DIR --vix DIR --crypto DIR --minutes DIR
(--prices and --vix as in flow_lab.py, --crypto an app bars folder, --minutes as in intraday_lab.py; takes five minutes)
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db  # noqa: E402
from app.engine import intraday as rule  # noqa: E402
from app.engine.trial import book  # noqa: E402
from app.engine.trial.engine import BORROW, Trial  # noqa: E402
from app.engine.trial.feed import COINS, NoPrice, Quote  # noqa: E402
from app.store import NY, BarStore  # noqa: E402
from scripts import crypto_lab, flow_lab, intraday_lab  # noqa: E402
from scripts.edge_stats import CUT, stats  # noqa: E402

FUNDS = ("SPY", "IEF", "SVXY")


class DailyFeed:
    """The day's close as the live price; also the store the trial reads its history from."""

    def __init__(self, world: flow_lab.World, coins: dict[str, pd.Series]):
        self.world, self.day, self.coin_day = world, None, None
        self.closes = {**{s: world.px[s]["close"].dropna() for s in FUNDS}, **coins}

    def load(self, market: str, symbol: str) -> pd.DataFrame:
        return pd.DataFrame({"close": self.closes[symbol]})

    def quote(self, symbol: str, now: datetime, max_age: float = 0) -> Quote:
        if symbol in ("^VIX", "^VIX3M"):
            return Quote(float((self.world.vix if symbol == "^VIX" else self.world.vix3m)[self.day]), now, None)
        return Quote(float(self.closes[symbol][self.coin_day if symbol in COINS else self.day]), now, None)

    def dividend(self, symbol: str, day) -> float:
        return 0.0                                                       # the closes are adjusted

    def close(self, symbol: str, day) -> float:
        return float(self.closes[symbol][pd.Timestamp(day)])


class MinuteFeed:
    def __init__(self, sessions: list[pd.DataFrame]):
        self.sessions, self.i, self.minute, self.price = sessions, 0, 0, 0.0
        self.halves = [half_hours(d) for d in sessions]

    def quote(self, symbol: str, now: datetime, max_age: float = 0) -> Quote:
        return Quote(self.price, now, None)

    def today(self, symbol: str, day) -> pd.DataFrame:
        d = self.sessions[self.i]
        return d[rule.minute_of(d.index) <= self.minute]

    def past(self, symbol: str, day, sessions: int = rule.DAYS + 1) -> list[pd.DataFrame]:
        return self.halves[self.i - sessions:self.i]


def half_hours(d: pd.DataFrame) -> pd.DataFrame:
    """As Yahoo gives past days."""
    g = d.groupby(rule.minute_of(d.index) // 30 * 30)
    out = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last(), "volume": g["volume"].sum()})
    out.index = pd.DatetimeIndex([d.index[0].normalize() + pd.Timedelta(minutes=int(m)) for m in out.index])
    return out


def new_book(folder: Path, name: str):
    conn = db.connect(folder / f"{name}.db")
    book.ready(conn)
    return conn


def daily(world: flow_lab.World, coins: dict[str, pd.Series], conn, start: str) -> pd.DataFrame:
    """Returns of flows, calm and coins. Coins trade at the next close, as in their lab; live it is seven minutes after midnight."""
    feed = DailyFeed(world, coins)
    days = world.index[(world.index >= start) & (world.index <= min(c.index[-1] for c in coins.values()))]
    for d in pd.date_range(days[0], days[-1]):
        feed.coin_day = d
        Trial(conn, feed, datetime(d.year, d.month, d.day, 0, 7, tzinfo=UTC), feed).coins((d - timedelta(days=1)).date())
        if d in days:
            feed.day = d
            t = Trial(conn, feed, datetime(d.year, d.month, d.day, 15, 50, tzinfo=NY), feed)
            t.flows()
            t.calm()
            for m in ("flows", "calm", "coins"):
                book.mark(conn, d.date(), m, {s: float(feed.closes[s][d]) for s in book.units(conn, m)}, float(world.bills[d]), BORROW)
        conn.commit()
    v = book.values(conn)
    v.index = pd.DatetimeIndex(v.index)
    return v.pct_change().iloc[1:]


def by_minute(bars: pd.DataFrame, conn) -> pd.Series:
    sessions = [d for _, d in bars.groupby(bars.index.date)]
    feed, out = MinuteFeed(sessions), {}
    for i in range(rule.DAYS + 2, len(sessions)):
        d, feed.i = sessions[i], i
        at, midnight = rule.minute_of(d.index), d.index[0].normalize().to_pydatetime()
        for m in (m for m in rule.DECISIONS if m <= at[-1]):
            now = d["open"][at == m]
            feed.minute, feed.price = m, float(now.iloc[0]) if len(now) else rule.price_at(d, m)
            t = Trial(conn, None, midnight + timedelta(minutes=m), feed)
            with suppress(NoPrice):                                      # a hole in the minutes: live, a missed decision
                t.intraday(m)
        feed.price = float(d["close"].iloc[-1])
        t.flat()
        before = book.last_value(conn, "intraday")
        book.mark(conn, midnight.date(), "intraday", {}, 0.0, BORROW)
        conn.commit()
        out[pd.Timestamp(midnight.date())] = book.last_value(conn, "intraday") / before - 1
    return pd.Series(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("prices", "vix", "crypto", "minutes"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--start", default=str(CUT.date()))
    a = ap.parse_args()
    world, store = flow_lab.World(a.prices, a.vix), BarStore(a.crypto)
    coins = {s: store.load("crypto", s)["close"] for s in COINS}
    closes = pd.DataFrame(coins)
    lab = {"flows": flow_lab.m1(world), "calm": flow_lab.v1(world),
           "coins": crypto_lab.ensemble(closes, closes * 1e9, world.bills, 2, list(COINS))["equity"].reindex(world.index).pct_change()}
    with tempfile.TemporaryDirectory() as tmp:
        app = {k: r for k, r in daily(world, coins, new_book(Path(tmp), "daily"), a.start).items()}
        bars = intraday_lab.load(a.minutes, "QQQ")
        bars = bars[bars.index >= pd.Timestamp(a.start, tz="America/New_York")]
        lab["intraday"], app["intraday"] = intraday_lab.backtest(bars, 1.0, intraday_lab.COST)["ret"], by_minute(bars, new_book(Path(tmp), "minutes"))
    none = world.bills * 0
    for k, mine in app.items():
        theirs, rf = lab[k].reindex(mine.index), none if k == "intraday" else world.bills
        x, y = stats(theirs, rf, 252), stats(mine, rf, 252)
        print(f"{k:9} {mine.index[0].date()} to {mine.index[-1].date()}  lab {x['cagr']:+.1%} a year, Sharpe {x['sharpe']:.2f} | app {y['cagr']:+.1%}, "
              f"{y['sharpe']:.2f} | correlation {mine.corr(theirs):.4f}, days within 0.05%: {((mine - theirs).abs() < 5e-4).mean():.0%}")


if __name__ == "__main__":
    main()
