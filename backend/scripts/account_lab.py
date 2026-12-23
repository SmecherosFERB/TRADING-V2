"""The whole-account test: the app as configured, replayed on history next to SPY and 60/40 SPY/IEF.

Usage:  uv run python scripts/account_lab.py --stocks <bars dir> --crypto <crypto_store.py output> --etfs <bars dir>
            --members <historical S&P 500 csv> [--cache trades.pkl] [--out report.md] [--json app/research/account_test.json]

The portfolios run at their capital shares (re-set monthly) with the signal strategies' trades, their limits and the
cash budget; a stock counts only while it was in the S&P 500, a coin only while it was among the 100 most traded, and
both lists include what has died since (2026-12-23). Open trades are valued every day. Most signals find no free cash, so the result depends on
which same-day signals come first: every number is the median over many random orders (2026-12-23; before, one
alphabetical order was reported). Verdict, fixed on 2026-12-12: "beats SPY" only with a higher Sharpe in BOTH periods
and a smaller worst drop.
"""
from __future__ import annotations

import argparse
import json
import sys
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from app.config import get_param, set_overrides  # noqa: E402
from app.engine import perfstats as ps  # noqa: E402
from app.engine import portfolios as pf  # noqa: E402
from app.engine.account_sim import simulate_account  # noqa: E402
from app.engine.corebook.book import COIN_SHARE  # noqa: E402
from app.engine.costs import cost_of  # noqa: E402
from app.engine.cryptobook.universe import eligible  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts import edge_stats  # noqa: E402
from scripts.strategy_lab import cutoff_for, run_lab  # noqa: E402

TEST_START = "2017-12-29"   # fixed window (the first rebalance of the stock momentum sleeve) so every run compares
TRIALS = 101  # every variant tried since 2026-12-12, the four rounds of the new-edges program included
COST_LEVELS = (1.0, 2.0, 3.0)
CRYPTO_SHARE = {"Momentum crypto": 1.0, "Fast crypto trend": 1.0, "Core book": COIN_SHARE}   # how much of a sleeve is coins
SIGNALS = ("pullback", "high52", "momentum_burst")
BAND = lambda: float(get_param("account.rebalance_band_pct") or 0) / 100   # noqa: E731  (G13)


def load(store: BarStore, market: str, syms=None, skip=()) -> dict[str, pd.Series]:
    d = store.root / market
    names = syms if syms is not None else [p.stem for p in sorted(d.glob("*.parquet"))]
    out = {}
    for s in names:
        if s in skip:
            continue
        b = store.load(market, s)
        if b is not None and len(b) > 30:
            out[s] = clean(b)["close"]
    return out


class Members:
    """Point-in-time S&P 500 membership from a csv of (date, comma-separated tickers) on every change date."""

    def __init__(self, path: Path):
        df = pd.read_csv(path, parse_dates=["date"]).sort_values("date")
        self.dates = list(df["date"])
        self.sets = [frozenset(t.replace(".", "-") for t in x.split(",")) for x in df["tickers"]]

    def on(self, day) -> frozenset:
        return self.sets[max(0, bisect_right(self.dates, pd.Timestamp(day)) - 1)]

    def ever_since(self, start) -> set:
        """Every stock that was a member on any day from `start` on (the list in force then, and every later one)."""
        out: set = set(self.on(start))
        for d, s in zip(self.dates, self.sets, strict=True):
            if d >= pd.Timestamp(start):
                out |= s
        return out


class CoinMembers:
    """Which coins counted on a day: the `top` by median 30-day dollar volume, at least 90 days old, still trading
    (scripts/crypto_store.py). The app itself takes the biggest by market value, which nobody recorded for the past."""

    def __init__(self, crypto: BarStore, top: int = 100):
        bars = {p.stem: clean(crypto.load("crypto", p.stem)) for p in sorted((crypto.root / "crypto").glob("*.parquet"))}
        days = pd.date_range(min(b.index[0] for b in bars.values()), max(b.index[-1] for b in bars.values()))
        closes = pd.DataFrame({s: b["close"] for s, b in bars.items()}).reindex(days)
        money = pd.DataFrame({s: b["close"] * b["volume"] for s, b in bars.items()}).reindex(days)
        self.table = eligible(closes, money, top, 90, 0.0)

    def on(self, day) -> frozenset:
        d = pd.Timestamp(day)
        return frozenset(self.table.columns[self.table.loc[d]]) if d in self.table.index else frozenset()


def masked(closes: dict[str, pd.Series], members: Members | CoinMembers | None) -> dict[str, pd.Series]:
    """Prices only while the stock was a member (NaN otherwise): pickers never see a non-member."""
    if members is None:
        return closes
    if isinstance(members, CoinMembers):
        return {s: c.where(members.table[s].reindex(c.index).fillna(False)) for s, c in closes.items() if s in members.table}
    out = {}
    for s, c in closes.items():
        keep = [s in members.on(d) for d in c.index]
        out[s] = c.where(pd.Series(keep, index=c.index))
    return out


def spy_close(etfs: BarStore, stocks: BarStore) -> pd.Series:
    b = etfs.load("stocks", "SPY")
    if b is None or b.empty:
        b = stocks.load("stocks", "SPY")
    return clean(b)["close"]


def equity_on(eq: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    return eq.reindex(eq.index.union(index)).ffill().reindex(index)


def sleeves(stocks: BarStore, crypto: BarStore, etfs: BarStore, members: Members | None, coins: CoinMembers | None) -> tuple[dict, pd.Timestamp]:
    out, starts = {}, []
    mp = get_param("strategies.momentum_portfolio")
    spy = spy_close(etfs, stocks)
    btc = clean(crypto.load("crypto", "BTC"))["close"]
    for m, bench, store, per_year in (("stocks", spy, stocks, 252), ("crypto", btc, crypto, 365)):
        p = mp[m]
        if not (mp["enabled"] and mp["markets"][m]):
            continue
        closes = load(store, m, skip=("SPY", "QQQ"))
        closes = masked(closes, members if m == "stocks" else coins)
        idx = bench.index
        days = [d for d in pf.rebalance_days(idx, p["rebalance"]) if d >= idx[0] + pd.Timedelta(days=int(p["lookback_days"] * 1.5))]
        sched = pf.momentum_schedule(closes, bench, days, p["lookback_days"], p["skip_days"], p["holdings"],
                                     p["market_filter"], p.get("min_price", 0), vol_target=float(p.get("vol_target_pct", 0)) / 100,
                                     vol_lookback=int(p.get("vol_lookback_days", 126)), per_year=per_year,
                                     buffer=int(p.get("hold_buffer", 0)))
        eq, _ = pf.run_schedule({k: v.ffill() for k, v in closes.items()}, sched, cost_of(m), band=BAND())
        out[f"Momentum {m}"] = (eq, float(p["capital_pct"]) / 100)
        starts.append(next((d for d in days if sched[d]), days[0]))   # the first rebalance that holds something
    if get_param("strategies.core_book.enabled"):
        out["Core book"] = (core_book(etfs, crypto), float(get_param("strategies.core_book.capital_pct")) / 100)
    ct = get_param("strategies.crypto_trend")
    if ct["enabled"]:
        closes = load(crypto, "crypto", [s for s, on in ct["assets"].items() if on])
        days = [d for d in pf.rebalance_days(btc.index, "weekly") if d >= btc.index[0] + pd.Timedelta(days=int(ct["lookback_days"]) + 7)]
        eq, _ = pf.run_schedule(closes, pf.crypto_trend_schedule(closes, days, int(ct["lookback_days"])), cost_of("crypto"), band=BAND())
        out["Fast crypto trend"] = (eq, float(ct["capital_pct"]) / 100)
    return out, max(starts) if starts else spy.index[0]


def signal_trades(stocks: BarStore, crypto: BarStore, members: Members | None, coins: CoinMembers | None, today: date) -> list[dict]:
    trades = []
    on = [s for s in SIGNALS if get_param(f"strategies.{s}.enabled")]
    st = [s for s in on if get_param(f"strategies.{s}.markets.stocks")]
    cr = [s for s in on if get_param(f"strategies.{s}.markets.crypto")]
    if st:
        _, t = run_lab(stocks, "stocks", st, {"live": {}}, today=today)
        ts = t["live"]
        if members is not None:
            ts = [x for x in ts if x["symbol"] in members.on(x["signal_date"])]
        trades += [{**x, "setup": x["setup"], "market": "stocks"} for x in ts]
    if cr:
        _, t = run_lab(crypto, "crypto", cr, {"live": {}}, today=today, benchmark="BTC")
        ts = t["live"] if coins is None else [x for x in t["live"] if x["symbol"] in coins.on(x["signal_date"])]
        trades += [{**x, "setup": x["setup"], "market": "crypto"} for x in ts]
    return trades


def periods(eq: pd.Series, cut: pd.Timestamp) -> dict:
    return {"older": ps.stats(eq[eq.index < cut]), "recent": ps.stats(eq[eq.index >= cut]), "all": ps.stats(eq)}


def fmt(s: dict) -> str:
    def f(x, pct=True):
        return "n/a" if x is None else (f"{x * 100:+.1f}%" if pct else f"{x:.2f}")
    return f"{f(s['cagr'])} a year · Sharpe {f(s['sharpe'], False)} · max DD {f(s['max_drawdown'])}"


def core_book(etfs: BarStore, crypto: BarStore) -> pd.Series:
    """The Core book's equity from the same price files as the other sleeves (design 2026-12-23-core-book)."""
    from app.engine.corebook import book, simulate
    from app.engine.corebook.sleeves import COINS, TREND_ASSETS

    closes = {**load(etfs, "stocks", [s for s in (*TREND_ASSETS, book.BILLS) if s not in COINS]), **load(crypto, "crypto", COINS)}
    px = book.align(closes)
    bills = px.pop(book.BILLS).pct_change(fill_method=None)
    cost = {s: cost_of("crypto" if s in COINS else "stocks") for s in px}
    return simulate.simulate(px, book.targets(px), cost, bills).equity


@dataclass(frozen=True)
class Data:
    """Folders of price files and the S&P 500 membership csv."""
    stocks: str
    crypto: str
    etfs: str
    members: str


def costs(times: float) -> dict:
    return {"costs.stocks": 0.001 * times, "costs.crypto": 0.002 * times}


def trades_at(job: tuple[Data, float]) -> list[dict]:
    """The configured strategies' trades at `times` the usual costs (the slow part)."""
    d, times = job
    set_overrides(costs(times))
    crypto = BarStore(Path(d.crypto))
    return signal_trades(BarStore(Path(d.stocks)), crypto, Members(Path(d.members)), CoinMembers(crypto), date.today())


def load_trades(d: Data, levels: tuple[float, ...], cache: Path | None, pool) -> dict[float, list[dict]]:
    """Cost level → trades; levels missing from the cache file are computed and added to it."""
    have = pd.read_pickle(cache) if cache and cache.exists() else {}
    missing = [k for k in levels if k not in have]
    have |= dict(zip(missing, pool.map(trades_at, [(d, k) for k in missing]), strict=True))
    if cache and missing:
        pd.to_pickle(have, cache)
    return have


@dataclass(frozen=True)
class World:
    """Everything one cost level and one set of settings needs; `replay(seed)` runs the account once."""
    parts: dict[str, tuple[pd.Series, float]]
    trades: list[dict]
    index: pd.DatetimeIndex
    spy: pd.Series
    cut: pd.Timestamp
    limits: dict

    def replay(self, seed: int) -> dict:
        return simulate_account(self.parts, self.trades, self.index, seed=seed, **self.limits)


def world(d: Data, trades: list[dict]) -> World:
    """The world under the current settings."""
    stocks, crypto, etfs = (BarStore(Path(p)) for p in (d.stocks, d.crypto, d.etfs))
    sl, start = sleeves(stocks, crypto, etfs, Members(Path(d.members)), CoinMembers(crypto))
    spy = spy_close(etfs, stocks)
    start = max(start, pd.Timestamp(TEST_START))
    end = min(min(eq.index[-1] for eq, _ in sl.values()), spy.index[-1])
    index = spy.index[(spy.index >= start) & (spy.index <= end)]
    risk = get_param("strategies.pullback.risk")
    cap = float(get_param("account.crypto_cap_pct")) / 100 if get_param("account.crypto_cap") else None
    return World(
        parts={k: (equity_on(eq, index).pct_change().fillna(0.0), w) for k, (eq, w) in sl.items()},
        trades=[t for t in trades if pd.Timestamp(t["signal_date"]) >= start
                and all(get_param(f"strategies.{t['setup']}.{x}") for x in ("enabled", "money", f"markets.{t['market']}"))],
        index=index, spy=spy, cut=pd.Timestamp(cutoff_for(date.today(), int(get_param("validation.recent_years")))),
        limits={"risk_pct": risk["per_trade_pct"] / 100, "max_positions": risk["max_positions"],
                "max_open_risk_pct": risk["max_open_risk_pct"] / 100,
                "max_position_pct": float(get_param("plan.max_position_pct")) / 100,
                "cash_check": bool(get_param("account.cash_check")), "crypto_cap": cap,
                "crypto_reserved": sum(w * CRYPTO_SHARE.get(k, 0.0) for k, (_, w) in sl.items())})


def typical(rows: list[dict]) -> dict:
    """The median of every number over the replays, per period."""
    return {p: {k: median(r[p][k] for r in rows) for k in rows[0][p]} for p in rows[0]}


def beats(a: dict, b: dict) -> bool:
    """The rule fixed on 2026-12-12: a higher Sharpe in both periods and a smaller worst drop."""
    return (all(a[p]["sharpe"] > b[p]["sharpe"] for p in ("older", "recent"))
            and a["all"]["max_drawdown"] > b["all"]["max_drawdown"])


def cost_row(job: tuple[Data, float, list[dict], int]) -> dict:
    """The typical account at `times` the usual costs."""
    d, times, trades, orders = job
    set_overrides(costs(times))
    w = world(d, trades)
    orders = orders if w.trades else 1
    acct = typical([periods(w.replay(seed)["equity"], w.cut) for seed in range(orders)])
    return {"multiple": int(times), "beats_spy": beats(acct, periods(hold(w.spy, w.index), w.cut)), "cagr": acct["all"]["cagr"],
            "sharpe_older": acct["older"]["sharpe"], "sharpe_all": acct["all"]["sharpe"], "sharpe_recent": acct["recent"]["sharpe"],
            "max_drawdown": acct["all"]["max_drawdown"]}


def hold(close: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    c = close.reindex(index)
    return c / c.iloc[0]


def sixty_forty(etfs: BarStore, spy: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    ief = load(etfs, "stocks", ["IEF"])["IEF"]
    days = [index[0], *pf.rebalance_days(index, "monthly")]
    eq, _ = pf.run_schedule({"SPY": spy, "IEF": ief}, {d: {"SPY": 0.6, "IEF": 0.4} for d in days}, cost_of("stocks"))
    return hold(equity_on(eq, index), index)


def signal_block(run: dict) -> dict:
    """Profit factor and shuffled-order drawdowns of one replay's signal trades (G4)."""
    taken = sorted(run["taken"], key=lambda t: t["exit_date"])
    factor = ps.profit_factor([t["r"] * t["size"] for t in taken])
    return {"profit_factor": None if factor is None else round(factor, 3),
            "monte_carlo": ps.monte_carlo_drawdowns([t["r"] * t["risk_pct"] for t in taken], runs=2000, seed=7)}


def report(d: Data, trades: dict[float, list[dict]], orders: int, pool) -> dict:
    """The app as configured, replayed in `orders` random same-day signal orders; what app/research serves."""
    set_overrides({})
    w = world(d, trades[1.0])
    orders = orders if w.trades else 1                                  # no signal has money: the order can't matter
    runs = [w.replay(seed) for seed in range(orders)]
    stats = [periods(r["equity"], w.cut) for r in runs]
    acct, spy_eq = typical(stats), hold(w.spy, w.index)
    spy = periods(spy_eq, w.cut)
    middle = min(range(orders), key=lambda i: sum(abs(stats[i][p]["sharpe"] - acct[p]["sharpe"]) for p in ("older", "recent")))
    run, eq = runs[middle], runs[middle]["equity"]                      # the replay closest to the medians: curve, months
    rows = {"Whole account (as configured)": acct, "SPY buy & hold": spy,
            "60/40 SPY/IEF": periods(sixty_forty(BarStore(Path(d.etfs)), w.spy, w.index), w.cut)}
    rows |= {f"{k} sleeve alone": periods((1 + r).cumprod(), w.cut) for k, (r, _) in w.parts.items()}
    span = lambda p: {k: f(s[p]["sharpe"] for s in stats) for k, f in (("low", min), ("median", median), ("high", max))}  # noqa: E731
    bills = edge_stats.bill_returns(Path(d.etfs))
    rets, spy_rets = eq.pct_change().dropna(), spy_eq.pct_change().dropna()
    monthly = ps.monthly_table(eq)
    step = max(1, len(eq) // 150)
    pts = lambda e: [{"d": x.date().isoformat(), "v": round(float(v), 4)} for x, v in e.iloc[::step].items()]  # noqa: E731
    return {
        "generated": date.today().isoformat(), "point_in_time": True, "start": str(w.index[0].date()), "end": str(w.index[-1].date()),
        "recent_from": str(w.cut.date()), "beats_spy": beats(acct, spy), "trials": TRIALS,
        "deflated_sharpe": round(ps.deflated_sharpe(rets, TRIALS), 3), "psr": round(ps.probabilistic_sharpe(rets, 0.0), 3),
        "orders": {"n": orders, "older": span("older"), "recent": span("recent"),
                   "beat_spy_older": sum(s["older"]["sharpe"] > spy["older"]["sharpe"] for s in stats) / orders,
                   "beat_spy_recent": sum(s["recent"]["sharpe"] > spy["recent"]["sharpe"] for s in stats) / orders,
                   "recent_return_above_spy": sum(s["recent"]["cagr"] > spy["recent"]["cagr"] for s in stats) / orders},
        "skipped_cash": int(median(r["skipped_cash"] for r in runs)), "taken": int(median(len(r["taken"]) for r in runs)),
        "signals": signal_block(run),
        "edge": {"rolling": ps.rolling_vs(eq, spy_eq, years=3),
                 "bootstrap": {k: (round(v, 4) if isinstance(v, float) else v)
                               for k, v in ps.bootstrap_sharpe_diff(rets, spy_rets, runs=2000, block=21, seed=7).items()}},
        "above_bills": {k: {p: round(v["sharpe"], 3) for p, v in edge_stats.parts(r, bills, 252).items()}
                        for k, r in (("account", rets), ("spy", spy_rets), ("core", w.parts["Core book"][0].iloc[1:]))},
        "cost_stress": list(pool.map(cost_row, [(d, k, trades[k], orders) for k in COST_LEVELS if k > 1])),
        "rows": rows,
        "monthly": {int(y): {c: (None if pd.isna(v) else round(float(v), 4)) for c, v in row.items()} for y, row in monthly.iterrows()},
        "curve": pts(eq), "spy_curve": pts(spy_eq)}


def neighbours(variants: Path, spy: dict) -> dict:
    """How many nearby settings (a variant_lab --json file) still beat SPY at the usual costs (G9)."""
    runs = {k: v["x1"] for k, v in json.loads(variants.read_text())["variants"].items() if v["adopt"] is not None}
    rows = [{"name": k, "sharpe": v["all"], "max_dd": v["dd"], "cagr": v["cagr"], "beats": beats(
        {"older": {"sharpe": v["older"]}, "recent": {"sharpe": v["recent"]}, "all": {"max_drawdown": v["dd"]}}, spy)}
            for k, v in runs.items()]
    n = sum(r["beats"] for r in rows)
    return {"robust": n >= 0.75 * len(rows), "beat": n, "runs": len(rows), "worst_sharpe": min(r["sharpe"] for r in rows),
            "worst_dd": min(r["max_dd"] for r in rows), "variants": rows}


def markdown(r: dict) -> str:
    o = r["orders"]
    rng = lambda x: f"{x['median']:.2f} ({x['low']:.2f}–{x['high']:.2f})"   # noqa: E731
    return "\n".join([
        "# Whole-account test — point-in-time S&P 500 members",
        f"{r['start']} → {r['end']} · recent period from {r['recent_from']} · median of {o['n']} random same-day signal orders",
        f"**Beats SPY by the pre-registered rule: {r['beats_spy']}** · Deflated Sharpe ({r['trials']} trials): {r['deflated_sharpe']:.2f}", "",
        "| | Older | Recent | Whole test |", "|---|---|---|---|",
        *[f"| {k} | {fmt(v['older'])} | {fmt(v['recent'])} | {fmt(v['all'])} |" for k, v in r["rows"].items()], "",
        f"Sharpe over the orders: older {rng(o['older'])}, recent {rng(o['recent'])}; above SPY's in {o['beat_spy_older'] * 100:.0f}% / "
        f"{o['beat_spy_recent'] * 100:.0f}% of the orders; recent return above SPY's in {o['recent_return_above_spy'] * 100:.0f}%", "",
        *[f"Costs ×{c['multiple']}: {c['cagr'] * 100:+.1f}% a year, Sharpe {c['sharpe_older']:.2f} / {c['sharpe_recent']:.2f}, "
          f"beats SPY: {c['beats_spy']}" for c in r["cost_stress"]], "",
        f"Typical replay: {r['taken']} signal trades taken, {r['skipped_cash']} skipped for cash; edge {json.dumps(r['edge'])}"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("stocks", "crypto", "etfs", "members"):
        ap.add_argument(f"--{x}", required=True)
    ap.add_argument("--orders", type=int, default=40)
    ap.add_argument("--cache", type=Path, help="keep the trades here between calls")
    ap.add_argument("--neighbours", type=Path, help="variant_lab --json of nearby settings, for the robustness line")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    d = Data(a.stocks, a.crypto, a.etfs, a.members)
    with ProcessPoolExecutor(4) as pool:
        r = report(d, load_trades(d, COST_LEVELS, a.cache, pool), a.orders, pool)
    if a.neighbours:
        r["robustness"] = neighbours(a.neighbours, r["rows"]["SPY buy & hold"])
    print(text := markdown(r))
    if a.out:
        a.out.write_text(text + "\n", encoding="utf-8")
    if a.json:
        a.json.write_text(json.dumps(r, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
