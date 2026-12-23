"""The whole-account test (design: docs/superpowers/specs/2026-12-12-upgrade-program-design.md, U2).

Usage:  uv run python scripts/account_lab.py --stocks <bars dir> --crypto <bars dir> --etfs <bars dir>
            [--members <historical S&P 500 csv>] [--out report.md] [--json app/research/account_test.json]

Replays the app as configured: the four portfolio sleeves at their capital shares (re-set monthly) and the three
signal strategies' trades (stocks + crypto, their limits, the cash budget), next to SPY buy-and-hold and 60/40
SPY/IEF. Verdict (fixed before the run): "beats SPY" only if the account's Sharpe is higher than SPY's in BOTH periods
AND its max drawdown is smaller. Deflated Sharpe with 60 trials.

--members: point-in-time S&P 500 membership (U3): a stock trade or momentum pick counts only while the stock was a
member, and the stock universe is the members' price files.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from app.config import get_param  # noqa: E402
from app.engine import perfstats as ps  # noqa: E402
from app.engine import portfolios as pf  # noqa: E402
from app.engine.account_sim import simulate_account  # noqa: E402
from app.engine.costs import cost_of  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.strategy_lab import cutoff_for, run_lab  # noqa: E402

TEST_START = "2017-12-29"   # fixed window (the first rebalance of the stock momentum sleeve) so every run compares
TRIALS = 73   # 60 until 2026-12-12; +10 for the 2026-12-13 round (D1, D2); +1 G2; +2 G13 (2026-12-23)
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
        ts = pd.Timestamp(day)
        i = max(0, sum(1 for d in self.dates if d <= ts) - 1) if ts < self.dates[-1] else len(self.dates) - 1
        return self.sets[i]

    def ever_since(self, start) -> set:
        """Every stock that was a member on any day from `start` on (the list in force then, and every later one)."""
        out: set = set(self.on(start))
        for d, s in zip(self.dates, self.sets, strict=True):
            if d >= pd.Timestamp(start):
                out |= s
        return out


def masked(closes: dict[str, pd.Series], members: Members | None) -> dict[str, pd.Series]:
    """Prices only while the stock was a member (NaN otherwise): pickers never see a non-member."""
    if members is None:
        return closes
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


def sleeves(stocks: BarStore, crypto: BarStore, etfs: BarStore, members: Members | None) -> tuple[dict, pd.Timestamp]:
    out, starts = {}, []
    mp = get_param("strategies.momentum_portfolio")
    spy = spy_close(etfs, stocks)
    btc = clean(crypto.load("crypto", "BTC"))["close"]
    for m, bench, store, per_year in (("stocks", spy, stocks, 252), ("crypto", btc, crypto, 365)):
        p = mp[m]
        if not (mp["enabled"] and mp["markets"][m]):
            continue
        closes = load(store, m, skip=("SPY", "QQQ"))
        if m == "stocks":
            closes = masked(closes, members)
        idx = bench.index
        days = [d for d in pf.rebalance_days(idx, p["rebalance"]) if d >= idx[0] + pd.Timedelta(days=int(p["lookback_days"] * 1.5))]
        sched = pf.momentum_schedule(closes, bench, days, p["lookback_days"], p["skip_days"], p["holdings"],
                                     p["market_filter"], p.get("min_price", 0), vol_target=float(p.get("vol_target_pct", 0)) / 100,
                                     vol_lookback=int(p.get("vol_lookback_days", 126)), per_year=per_year,
                                     buffer=int(p.get("hold_buffer", 0)))
        eq, _ = pf.run_schedule({k: v.ffill() for k, v in closes.items()}, sched, cost_of(m), band=BAND())
        out[f"Momentum {m}"] = (eq, float(p["capital_pct"]) / 100)
        starts.append(next((d for d in days if sched[d]), days[0]))   # the first rebalance that holds something
    tp = get_param("strategies.trend_portfolio")
    if tp["enabled"]:
        closes = {**load(etfs, "stocks", [s for s, on in tp["assets_stocks"].items() if on]),
                  **load(crypto, "crypto", [s for s, on in tp["assets_crypto"].items() if on])}
        days = [d for d in pf.rebalance_days(spy.index, "monthly") if d >= spy.index[0] + pd.Timedelta(days=int(tp["sma_days"] * 1.5))]
        eq, _ = pf.run_schedule(closes, pf.trend_schedule(closes, days, tp["sma_days"]), cost_of("stocks"), band=BAND())
        out["Multi-asset trend"] = (eq, float(tp["capital_pct"]) / 100)
    ct = get_param("strategies.crypto_trend")
    if ct["enabled"]:
        closes = load(crypto, "crypto", [s for s, on in ct["assets"].items() if on])
        days = [d for d in pf.rebalance_days(btc.index, "weekly") if d >= btc.index[0] + pd.Timedelta(days=int(ct["lookback_days"]) + 7)]
        eq, _ = pf.run_schedule(closes, pf.crypto_trend_schedule(closes, days, int(ct["lookback_days"])), cost_of("crypto"), band=BAND())
        out["Fast crypto trend"] = (eq, float(ct["capital_pct"]) / 100)
    return out, max(starts) if starts else spy.index[0]


def signal_trades(stocks: BarStore, crypto: BarStore, members: Members | None, today: date) -> list[dict]:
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
        trades += [{**x, "setup": x["setup"], "market": "crypto"} for x in t["live"]]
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
    return simulate.simulate(px, book.targets(px, book.shares_of(["trend", "equity"])), cost, bills).equity


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stocks", required=True)
    ap.add_argument("--crypto", required=True)
    ap.add_argument("--etfs", required=True)
    ap.add_argument("--members", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--variant", default="A", choices=["A", "B", "C"],
                    help="D2 (2026-12-13): A as configured · B stock momentum off, its share kept as cash · "
                         "C stock momentum off, its share held in SPY")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="G9 (2026-12-23): override one setting for this run, e.g. strategies.trend_portfolio.sma_days=150")
    ap.add_argument("--core-pct", type=float, default=0.0,
                    help="Core book (2026-12-23): replaces the multi-asset trend, at this %% of the account")
    ap.add_argument("--crypto-cap", type=float, default=None,
                    help="G2 (2026-12-23): cap on crypto signals + crypto portfolios, %% of the account (default: the setting)")
    a = ap.parse_args()
    if a.set:
        import yaml

        from app.config import set_overrides
        set_overrides({k: yaml.safe_load(v) for k, v in (x.split("=", 1) for x in a.set)})
    stocks, crypto, etfs = BarStore(Path(a.stocks)), BarStore(Path(a.crypto)), BarStore(Path(a.etfs))
    members = Members(Path(a.members)) if a.members else None
    today = date.today()
    cut = pd.Timestamp(cutoff_for(today, int(get_param("validation.recent_years"))))
    sl, start = sleeves(stocks, crypto, etfs, members)
    spy = spy_close(etfs, stocks)
    if a.variant in ("B", "C") and "Momentum stocks" in sl:
        _, w = sl.pop("Momentum stocks")
        if a.variant == "C":
            sl["SPY core"] = (spy / spy.iloc[0], w)
    if a.core_pct:
        sl.pop("Multi-asset trend", None)
        sl["Core book"] = (core_book(etfs, crypto), a.core_pct / 100)
    start = max(start, pd.Timestamp(TEST_START))
    end = min(min(eq.index[-1] for eq, _ in sl.values()), spy.index[-1])
    index = spy.index[(spy.index >= start) & (spy.index <= end)]
    rets = {k: equity_on(eq, index).pct_change().fillna(0.0) for k, (eq, _) in sl.items()}
    trades = [t for t in signal_trades(stocks, crypto, members, today) if pd.Timestamp(t["signal_date"]) >= start]
    risk = float(get_param("strategies.pullback.risk.per_trade_pct")) / 100
    tp = get_param("strategies.trend_portfolio")
    trend_crypto = (sum(1 for on in tp["assets_crypto"].values() if on)
                    / max(1, sum(1 for on in [*tp["assets_stocks"].values(), *tp["assets_crypto"].values()] if on)))
    crypto_reserved = sum(w for k, (_, w) in sl.items() if k in ("Momentum crypto", "Fast crypto trend")) + (
        sl["Multi-asset trend"][1] * trend_crypto if "Multi-asset trend" in sl else 0.0)
    cap_pct = a.crypto_cap if a.crypto_cap is not None else (
        float(get_param("account.crypto_cap_pct")) if get_param("account.crypto_cap") else None)
    cap = cap_pct / 100 if cap_pct else None
    run = simulate_account({k: (rets[k], w) for k, (_, w) in sl.items()}, trades, index, risk_pct=risk,
                           crypto_cap=cap, crypto_reserved=crypto_reserved,
                           max_positions=int(get_param("strategies.pullback.risk.max_positions")),
                           max_open_risk_pct=float(get_param("strategies.pullback.risk.max_open_risk_pct")) / 100,
                           max_position_pct=float(get_param("plan.max_position_pct")) / 100,
                           cash_check=bool(get_param("account.cash_check")))
    acct = run["equity"]
    spy_eq = spy.reindex(index) / spy.reindex(index).iloc[0]
    ief = load(etfs, "stocks", ["IEF"]).get("IEF")
    sixty = None
    if ief is not None:
        days = pf.rebalance_days(index, "monthly")
        e, _ = pf.run_schedule({"SPY": spy, "IEF": ief}, {d: {"SPY": 0.6, "IEF": 0.4} for d in [index[0], *days]},
                               cost_of("stocks"))
        sixty = equity_on(e, index)
        sixty = sixty / sixty.iloc[0]
    res = {"Whole account (as configured)": periods(acct, cut), "SPY buy & hold": periods(spy_eq, cut)}
    if sixty is not None:
        res["60/40 SPY/IEF"] = periods(sixty, cut)
    if "Momentum crypto" in sl:   # information only (not the rule): its 100-coin list is today's (survivorship)
        alt = simulate_account({k: (rets[k], w) for k, (_, w) in sl.items() if k != "Momentum crypto"}, trades, index,
                               risk_pct=risk, max_positions=int(get_param("strategies.pullback.risk.max_positions")),
                               max_open_risk_pct=float(get_param("strategies.pullback.risk.max_open_risk_pct")) / 100,
                               max_position_pct=float(get_param("plan.max_position_pct")) / 100,
                               cash_check=bool(get_param("account.cash_check")))
        res["Account without crypto momentum (information only)"] = periods(alt["equity"], cut)
    for k in sl:
        res[f"{k} sleeve alone"] = periods(equity_on(sl[k][0], index) / equity_on(sl[k][0], index).iloc[0], cut)
    a_, s_ = res["Whole account (as configured)"], res["SPY buy & hold"]
    beats = (all(a_[p]["sharpe"] is not None and s_[p]["sharpe"] is not None and a_[p]["sharpe"] > s_[p]["sharpe"]
                 for p in ("older", "recent")) and a_["all"]["max_drawdown"] > s_["all"]["max_drawdown"])
    r = acct.pct_change().dropna()
    dsr = ps.deflated_sharpe(r, TRIALS)
    psr = ps.probabilistic_sharpe(r, 0.0)
    monthly = ps.monthly_table(acct)
    by_setup = {}
    for t in run["taken"]:
        by_setup.setdefault(f"{t['setup']} ({t['market']})", []).append(t["r"])
    cash_note = (f"{run['skipped_cash']} signal trades skipped for lack of free cash, {run['skipped_crypto_cap']} by the "
                 f"crypto cap ({'off' if cap is None else f'{cap_pct:g}%'}), {len(run['taken'])} taken")
    taken = sorted(run["taken"], key=lambda t: t["exit_date"])
    pnl = [t["r"] * t["risk_pct"] for t in taken]                       # each trade's result as a share of the account
    mc = ps.monte_carlo_drawdowns(pnl, runs=2000, seed=7)
    pf_r = ps.profit_factor([t["r"] * t["size"] for t in taken])
    roll = ps.rolling_vs(acct, spy_eq, years=3)                         # G11: how reliable is the edge?
    boot = ps.bootstrap_sharpe_diff(acct.pct_change().dropna(), spy_eq.pct_change().dropna(), runs=2000, block=21, seed=7)
    lines = [f"# Whole-account test — {'point-in-time S&P 500 members' if members else 'today’s stock list (survivorship)'}",
             f"{index[0].date()} → {index[-1].date()} · recent period from {cut.date()} · {cash_note}",
             f"**Beats SPY by the pre-registered rule: {beats}** · Deflated Sharpe ({TRIALS} trials): {dsr:.2f} · "
             f"probabilistic Sharpe > 0: {psr:.2f}", "",
             "| | Older | Recent | Whole test |", "|---|---|---|---|",
             *[f"| {k} | {fmt(v['older'])} | {fmt(v['recent'])} | {fmt(v['all'])} |" for k, v in res.items()], "",
             f"Edge over SPY: in {roll['windows']} rolling 3-year windows the account's Sharpe was higher in "
             f"{roll['sharpe_share'] * 100:.0f}% and its return in {roll['return_share'] * 100:.0f}%; block bootstrap "
             f"(2,000 runs) of the Sharpe difference: 5th–95th percentile {boot['p5']:+.2f} to {boot['p95']:+.2f}, "
             f"above zero in {boot['share_above_zero'] * 100:.0f}% of runs", "",
             f"Signal trades: profit factor {pf_r:.2f} · their drawdown in this history {mc['history'] * 100:.1f}% of the "
             f"account; in 2,000 random orders median {mc['median'] * 100:.1f}%, worst 5% {mc['worst_5pct'] * 100:.1f}%", "",
             "Signal trades taken, average R: " + ", ".join(f"{k} {sum(v) / len(v):+.2f}R × {len(v)}" for k, v in sorted(by_setup.items())), "",
             "Monthly returns of the whole account:", "",
             "| Year | " + " | ".join(monthly.columns) + " |", "|" + "---|" * (len(monthly.columns) + 1),
             *[f"| {y} | " + " | ".join("" if pd.isna(v) else f"{v * 100:+.1f}" for v in row) + " |" for y, row in monthly.iterrows()]]
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    if a.json:
        step = max(1, len(acct) // 150)
        pts = lambda e: [{"d": d.date().isoformat(), "v": round(float(v), 4)} for d, v in e.iloc[::step].items()]  # noqa: E731
        out = {"generated": today.isoformat(), "point_in_time": bool(members), "start": str(index[0].date()),
               "end": str(index[-1].date()), "recent_from": str(cut.date()), "beats_spy": beats,
               "deflated_sharpe": round(dsr, 3), "psr": round(psr, 3), "trials": TRIALS,
               "skipped_cash": run["skipped_cash"], "taken": len(run["taken"]),
               "skipped_crypto_cap": run["skipped_crypto_cap"], "crypto_cap_pct": cap_pct,
               "signals": {"profit_factor": None if pf_r is None else round(pf_r, 3), "monte_carlo": mc},
               "edge": {"rolling": roll, "bootstrap": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in boot.items()}},
               "rows": {k: v for k, v in res.items()}, "monthly": {int(y): {c: (None if pd.isna(v) else round(float(v), 4)) for c, v in row.items()}
                                                                for y, row in monthly.iterrows()},
               "curve": pts(acct), "spy_curve": pts(spy_eq)}
        Path(a.json).write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
