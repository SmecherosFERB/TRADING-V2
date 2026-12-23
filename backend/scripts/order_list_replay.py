"""Does the app's own list of orders earn what the whole-account test says? Day by day, the Core book and the fast crypto trend are
traded through `alpaca_portfolios.plan_orders`, the code behind "Trades to place", from one pot of money.

Usage: uv run python scripts/order_list_replay.py --etfs <bars dir> --crypto <bars dir> [--fee 1] [--band 10] [--capital 10000] [--whole]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.alpaca_portfolios import plan_orders  # noqa: E402
from app.config import get_param, set_overrides  # noqa: E402
from app.engine import portfolios as pf  # noqa: E402
from app.engine.corebook import book  # noqa: E402
from app.engine.corebook.sleeves import COINS, TREND_ASSETS, week_ends  # noqa: E402
from app.engine.costs import cost_of  # noqa: E402
from app.engine.mybook import _whole  # noqa: E402
from app.engine.portfolio_track import band as coin_band  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.account_lab import load  # noqa: E402

START, RECENT = "2017-12-29", "2023-12-23"


def target(key: str, symbol: str, amount: float, close: float, on: pd.Timestamp, band_usd: float) -> dict:
    return {"key": key, "symbol": symbol, "market": "crypto" if symbol in COINS else "stocks", "amount": amount, "close": close,
            "rebalanced_on": str(on.date()), "band_usd": band_usd}


def replay(closes: dict[str, pd.Series], capital: float, fee: float, band: float) -> tuple[pd.Series, int, float]:
    """(account value on SPY's days, orders, lowest cash as a share of the account)."""
    px = book.align(closes)
    want, ends = book.targets(px), set(week_ends(px.index))
    coins = {s: closes[s] for s in COINS}
    look = int(get_param("strategies.crypto_trend.lookback_days"))
    checks = [d for d in pf.rebalance_days(coins["BTC"].index, "weekly") if d >= coins["BTC"].index[0] + pd.Timedelta(days=look + 7)]
    held = pf.crypto_trend_schedule(coins, checks, look)
    core, trend = (float(get_param(f"strategies.{k}.capital_pct")) / 100 for k in ("core_book", "crypto_trend"))
    days = pd.date_range(START, px.index[-1])
    prices = pd.DataFrame({s: c.reindex(c.index.union(days)).ffill().reindex(days) for s, c in closes.items()})

    cash, own, sent, value, orders, lowest = capital, {}, {}, {}, 0, 0.0
    decided = px.index[px.index < days[0]][-1]
    for day in days:
        price = prices.loc[day]
        account = cash + sum(q * price[s] for (_, s), q in own.items())
        targets = []
        if day in px.index:                                  # New York is open: funds can trade
            before = px.index[px.index.get_loc(day) - 1]
            decided = before if before in ends else decided
            w, money = want.loc[decided], account * core
            parts = {**{s: float(w[s]) for s in w.index}, book.BILLS: max(0.0, 1 - float(w.sum()))}
            targets += [target("core_book", s, x * money, float(price[s]), decided, band * money) for s, x in parts.items() if price[s] == price[s]]
        if past := [d for d in checks if d < day][-1:]:
            targets += [target("crypto_trend", s, x * account * trend, float(price[s]), past[0], coin_band() * x * account * trend)
                        for s, x in {**dict.fromkeys(COINS, 0.0), **held[past[0]]}.items()]
        todo, done = plan_orders(_whole(targets), own, sent, get_param("account.whole_shares"))
        sent |= done
        for o in todo:
            k = (o["key"], o["symbol"])
            own[k] = own.get(k, 0.0) + o["delta"]
            traded = o["delta"] * price[k[1]]
            cash -= traded + abs(traded) * cost_of("crypto" if k[1] in COINS else "stocks") + (0 if k[1] in COINS else fee)
            if abs(own[k]) < 1e-6:
                del own[k]
        orders, lowest = orders + len(todo), min(lowest, cash / account)
        if day in px.index:
            value[day] = cash + sum(q * price[s] for (_, s), q in own.items())
    return pd.Series(value), orders, lowest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--etfs", required=True, type=Path)
    ap.add_argument("--crypto", required=True, type=Path)
    ap.add_argument("--fee", type=float, default=0.0, help="dollars per fund order")
    ap.add_argument("--band", type=float, default=float(get_param("strategies.core_book.band_pct")), help="smallest change to trade, %% of the book")
    ap.add_argument("--capital", type=float, default=10000.0)
    ap.add_argument("--whole", action="store_true", help="whole shares only")
    a = ap.parse_args()
    set_overrides({"account.whole_shares": a.whole})
    funds = [s for s in (*TREND_ASSETS, book.BILLS) if s not in COINS]
    v, orders, lowest = replay({**load(BarStore(a.etfs), "stocks", funds), **load(BarStore(a.crypto), "crypto", COINS)}, a.capital, a.fee, a.band / 100)

    def yearly(x: pd.Series) -> float:
        return (x.iloc[-1] / x.iloc[0]) ** (252 / (len(x) - 1)) - 1

    print(f"{v.index[0].date()} to {v.index[-1].date()}: {yearly(v):+.1%} a year ({yearly(v[RECENT:]):+.1%} since {RECENT}), worst drop "
          f"{(v / v.cummax() - 1).min():.1%}, {orders / (len(v) / 252):.0f} orders a year, lowest cash {lowest:.1%}")


if __name__ == "__main__":
    main()
