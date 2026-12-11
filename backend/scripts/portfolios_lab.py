"""Portfolio strategies lab: the pre-registered checks of docs/superpowers/specs/2026-12-10-strategies-design.md.

Usage:  uv run python scripts/portfolios_lab.py --stocks <bars dir> --etfs <bars dir> [--out report.md]

- Momentum portfolio (stocks, crypto): "supported" if its return after costs beats the equal-weight universe (same
  rebalance) in BOTH periods. The caches hold today's members (survivorship), so the universe, not the index, is the
  fair benchmark.
- Multi-asset trend: "supported" if, against equal-weight buy-and-hold of the same assets (rebalanced monthly), its
  Sharpe ratio is higher in BOTH periods AND its maximum drawdown over the whole test is smaller.
- Volatility brake (docs/superpowers/specs/2026-12-11-vol-brake-crypto-trend-design.md), each market: braked vs
  unbraked momentum; "supported" if the whole-test max drawdown is smaller AND the Sharpe is higher in BOTH periods.
- Fast crypto trend (same spec): 28-day BTC/ETH trend vs equal-weight buy-and-hold (weekly); "supported" if its Sharpe
  is higher in BOTH periods AND its whole-test max drawdown is smaller. 14/56 days: information only.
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
from app.engine import portfolios as pf  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.store import BarStore  # noqa: E402

BENCH = {"stocks": "SPY", "crypto": "BTC"}
# pre-registered 2026-12-11 (not read from the settings, so a later settings change can't alter the check)
BRAKE = {"stocks": {"target": 0.16, "per_year": 252}, "crypto": {"target": 0.60, "per_year": 365}}
BRAKE_LOOKBACK = 126
FAST_LOOKBACK, FAST_INFO = 28, (14, 56)


def closes_of(store: BarStore, market: str, skip=()) -> dict[str, pd.Series]:
    out = {}
    for p in sorted((store.root / market).glob("*.parquet")):
        if p.stem in skip:
            continue
        b = store.load(market, p.stem)
        if b is not None and len(b):
            out[p.stem] = clean(b)["close"]
    return out


def fmt(st: dict) -> str:
    def f(x, pct=True):
        return "n/a" if x is None else (f"{x * 100:+.1f}%" if pct else f"{x:.2f}")
    return f"CAGR {f(st['cagr'])} · Sharpe {f(st['sharpe'], False)} · max DD {f(st['max_drawdown'])}"


def table(rows: list[tuple[str, dict]]) -> list[str]:
    out = ["| | Older | Recent | Whole test |", "|---|---|---|---|"]
    out += [f"| {name} | {fmt(s['older'])} | {fmt(s['recent'])} | {fmt(s['all'])} |" for name, s in rows]
    return out


def momentum(store: BarStore, market: str, cut: pd.Timestamp) -> tuple[dict, list[str]]:
    p = get_param("strategies.momentum_portfolio")[market]
    bench_sym = BENCH[market]
    closes = closes_of(store, market, skip=("SPY", "QQQ") if market == "stocks" else ())
    bench = clean(store.load(market, bench_sym))["close"]
    cost = float(get_param(f"costs.{market}"))
    idx = bench.index
    days = [d for d in pf.rebalance_days(idx, p["rebalance"]) if d >= idx[0] + pd.Timedelta(days=int(p["lookback_days"] * 1.5))]
    sched = pf.momentum_schedule(closes, bench, days, p["lookback_days"], p["skip_days"], p["holdings"],
                                 p["market_filter"], p.get("min_price", 0))
    ew = pf.equal_weight_schedule(closes, days, min_history=p["lookback_days"] + 1)
    eq_m, turn = pf.run_schedule(closes, sched, cost)
    eq_e, _ = pf.run_schedule(closes, ew, cost)
    start = days[0]
    eq_m, eq_e = eq_m[eq_m.index >= start], eq_e[eq_e.index >= start]
    hold = bench[bench.index >= start] / bench[bench.index >= start].iloc[0]
    s_m, s_e, s_b = pf.split_stats(eq_m, cut), pf.split_stats(eq_e, cut), pf.split_stats(hold, cut)
    ok = all(s_m[k]["cagr"] is not None and s_e[k]["cagr"] is not None and s_m[k]["cagr"] > s_e[k]["cagr"]
             for k in ("older", "recent"))
    years = (eq_m.index[-1] - eq_m.index[0]).days / 365.25
    lines = [f"### Momentum portfolio — {market}",
             f"{len(closes)} symbols · {p['holdings']} holdings · {p['lookback_days']}-day return skipping "
             f"{p['skip_days']} · {p['rebalance']} · market filter {p['market_filter']} · cost {cost:g} per traded value · "
             f"{eq_m.index[0].date()} → {eq_m.index[-1].date()} · turnover {turn / years:.1f}× a year",
             f"**Supported by the pre-registered rule: {ok}**", "",
             *table([("Momentum portfolio", s_m), ("Equal-weight universe (the rule's benchmark)", s_e),
                     (f"{bench_sym} buy & hold (context)", s_b)]), ""]
    return {"supported": ok, "momentum": s_m, "universe": s_e, "start": str(eq_m.index[0].date())}, lines


def brake(store: BarStore, market: str, cut: pd.Timestamp) -> tuple[dict, list[str]]:
    p = get_param("strategies.momentum_portfolio")[market]
    closes = closes_of(store, market, skip=("SPY", "QQQ") if market == "stocks" else ())
    bench = clean(store.load(market, BENCH[market]))["close"]
    cost = float(get_param(f"costs.{market}"))
    idx = bench.index
    days = [d for d in pf.rebalance_days(idx, p["rebalance"]) if d >= idx[0] + pd.Timedelta(days=int(p["lookback_days"] * 1.5))]
    args = (closes, bench, days, p["lookback_days"], p["skip_days"], p["holdings"], p["market_filter"], p.get("min_price", 0))
    b = BRAKE[market]
    off = pf.momentum_schedule(*args)
    on = pf.momentum_schedule(*args, vol_target=b["target"], vol_lookback=BRAKE_LOOKBACK, per_year=b["per_year"])
    eq_off, _ = pf.run_schedule(closes, off, cost)
    eq_on, turn = pf.run_schedule(closes, on, cost)
    start = days[0]
    eq_off, eq_on = eq_off[eq_off.index >= start], eq_on[eq_on.index >= start]
    s_off, s_on = pf.split_stats(eq_off, cut), pf.split_stats(eq_on, cut)
    ok = (s_on["all"]["max_drawdown"] > s_off["all"]["max_drawdown"]
          and all(s_on[k]["sharpe"] is not None and s_off[k]["sharpe"] is not None and s_on[k]["sharpe"] > s_off[k]["sharpe"]
                  for k in ("older", "recent")))
    exp = [sum(w.values()) for w in on.values() if w]
    lines = [f"### Volatility brake — momentum {market}",
             f"target {b['target'] * 100:.0f}% a year · {BRAKE_LOOKBACK}-day basket volatility · average exposure when "
             f"invested {sum(exp) / len(exp) * 100:.0f}% (min {min(exp) * 100:.0f}%) · {eq_on.index[0].date()} → {eq_on.index[-1].date()}",
             f"**Supported by the pre-registered rule: {ok}**", "",
             *table([("Momentum with the brake", s_on), ("Momentum without (the rule's benchmark)", s_off)]), ""]
    return {"supported": ok, "braked": s_on, "unbraked": s_off, "avg_exposure": sum(exp) / len(exp)}, lines


def fast_crypto(store: BarStore, cut: pd.Timestamp) -> tuple[dict, list[str]]:
    closes = {s: clean(store.load("crypto", s))["close"] for s in ("BTC", "ETH")}
    cost = float(get_param("costs.crypto"))
    idx = closes["BTC"].index
    days = [d for d in pf.rebalance_days(idx, "weekly") if d >= idx[0] + pd.Timedelta(days=max(FAST_INFO) + 7)]
    bh = pf.equal_weight_schedule(closes, days, min_history=1)
    eq_b, _ = pf.run_schedule(closes, bh, cost)
    start = days[0]
    eq_b = eq_b[eq_b.index >= start]
    s_b = pf.split_stats(eq_b, cut)
    rows, res = [], {}
    for lb in (FAST_LOOKBACK, *FAST_INFO):
        eq, turn = pf.run_schedule(closes, pf.crypto_trend_schedule(closes, days, lb), cost)
        eq = eq[eq.index >= start]
        st = pf.split_stats(eq, cut)
        res[lb] = st
        rows.append((f"{lb}-day trend" + ("" if lb == FAST_LOOKBACK else " (information only)"), st))
    s_t = res[FAST_LOOKBACK]
    ok = (all(s_t[k]["sharpe"] is not None and s_b[k]["sharpe"] is not None and s_t[k]["sharpe"] > s_b[k]["sharpe"]
              for k in ("older", "recent")) and s_t["all"]["max_drawdown"] > s_b["all"]["max_drawdown"])
    lines = ["### Fast crypto trend — BTC and ETH",
             f"held while the {FAST_LOOKBACK}-day return is positive · weekly · cost {cost:g} · "
             f"{eq_b.index[0].date()} → {eq_b.index[-1].date()}",
             f"**Supported by the pre-registered rule: {ok}**", "",
             *table([rows[0], ("Equal-weight buy & hold BTC + ETH (the rule's benchmark)", s_b), *rows[1:]]), ""]
    return {"supported": ok, "trend": s_t, "buy_hold": s_b, "info": {k: v for k, v in res.items() if k != FAST_LOOKBACK}}, lines


def trend(stores: dict[str, BarStore], cut: pd.Timestamp) -> tuple[dict, list[str]]:
    p = get_param("strategies.trend_portfolio")
    closes = {}
    for market, syms in (("stocks", p["assets_stocks"]), ("crypto", p["assets_crypto"])):
        for sym, on in syms.items():
            b = stores[market].load(market, sym) if on else None
            if b is not None:
                closes[sym] = clean(b)["close"]
    idx = closes["SPY"].index
    days = [d for d in pf.rebalance_days(idx, "monthly") if d >= idx[0] + pd.Timedelta(days=int(p["sma_days"] * 1.5))]
    cost = float(get_param("costs.stocks"))
    sched = pf.trend_schedule(closes, days, p["sma_days"])
    bh = pf.equal_weight_schedule(closes, days, min_history=p["sma_days"])
    eq_t, turn = pf.run_schedule(closes, sched, cost)
    eq_b, _ = pf.run_schedule(closes, bh, cost)
    start = days[0]
    eq_t, eq_b = eq_t[eq_t.index >= start], eq_b[eq_b.index >= start]
    s_t, s_b = pf.split_stats(eq_t, cut), pf.split_stats(eq_b, cut)
    ok = (all(s_t[k]["sharpe"] is not None and s_b[k]["sharpe"] is not None and s_t[k]["sharpe"] > s_b[k]["sharpe"]
              for k in ("older", "recent")) and s_t["all"]["max_drawdown"] > s_b["all"]["max_drawdown"])
    years = (eq_t.index[-1] - eq_t.index[0]).days / 365.25
    lines = ["### Multi-asset trend",
             f"{', '.join(closes)} · close above the {p['sma_days']}-day average · monthly · cost {cost:g} · "
             f"{eq_t.index[0].date()} → {eq_t.index[-1].date()} · turnover {turn / years:.1f}× a year",
             f"**Supported by the pre-registered rule: {ok}**", "",
             *table([("Multi-asset trend", s_t), ("Equal-weight buy & hold of the same assets (the rule's benchmark)", s_b)]), ""]
    return {"supported": ok, "trend": s_t, "buy_hold": s_b, "start": str(eq_t.index[0].date())}, lines


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stocks", required=True, help="bars dir with stocks/ and crypto/ (the research cache)")
    ap.add_argument("--etfs", required=True, help="bars dir with stocks/<ETF>.parquet")
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    cache, etfs = BarStore(Path(a.stocks)), BarStore(Path(a.etfs))
    today = date.today()
    cut = pd.Timestamp(date(today.year - int(get_param("validation.recent_years")), today.month, min(today.day, 28)))
    res, lines = {}, [f"Recent period from {cut.date()}", ""]
    for market in ("stocks", "crypto"):
        r, ls = momentum(cache, market, cut)
        res[f"momentum_{market}"], lines = r, lines + ls
    r, ls = trend({"stocks": etfs, "crypto": cache}, cut)
    res["trend"], lines = r, lines + ls
    for market in ("stocks", "crypto"):
        r, ls = brake(cache, market, cut)
        res[f"brake_{market}"], lines = r, lines + ls
    r, ls = fast_crypto(cache, cut)
    res["fast_crypto"], lines = r, lines + ls
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
