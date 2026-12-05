"""Robustness of the crypto core trend: neighbouring settings (one vectorbt batch) and a block-bootstrap luck check.

Usage:  uv run --group research python scripts/robustness_lab.py --bars ../data/bars [--out report.md]
Rule fixed before the run (docs/superpowers/specs/2026-12-04-crypto-core-trend-design.md, "Robustness check"):
robust if ≥ 75% of the 36 combinations beat buy-and-hold on Sharpe and drawdown in BOTH periods, and the trend's
Sharpe beats buy-and-hold's in ≥ 90% of 1,000 bootstrap samples.
"""
from __future__ import annotations

import argparse
import itertools
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_param  # noqa: E402
from app.engine.core_trend import COST, PERIODS, perf_stats, target_weights  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.strategy_lab import cutoff_for  # noqa: E402

HORIZON_SETS = [(10, 40, 90), (20, 60, 125), (30, 90, 180), (20, 60, 250)]
VOL_TARGETS = [0.35, 0.5, 0.65]
BANDS = [0.05, 0.10, 0.20]
BASELINE = ((20, 60, 125), 0.5, 0.10)
PASS_SHARE, BOOT_SHARE = 0.75, 0.90


def banded(targets: pd.DataFrame, band: float) -> pd.DataFrame:
    """Orders: the new target on days it differs from the last traded one by ≥ band in any coin, else NaN."""
    out = pd.DataFrame(np.nan, index=targets.index, columns=targets.columns)
    held = None
    for day, row in targets.iterrows():
        if row.isna().any():
            continue
        if held is None or (row - held).abs().max() >= band:
            out.loc[day] = row.values
            held = row
    return out


def run_grid(closes: dict[str, pd.Series], combos: list[tuple], cost: float = COST) -> dict[tuple, pd.Series]:
    """Equity per combination, all simulated in one vectorbt call (target-percent orders at the next close)."""
    import vectorbt as vbt

    px = pd.DataFrame(closes).dropna()
    sizes, prices = [], []
    for k, (hz, vt, band) in enumerate(combos):
        orders = banded(target_weights({c: px[c] for c in px}, horizons=hz, vol_target=vt), band).shift(1)
        orders.columns = pd.MultiIndex.from_product([[k], orders.columns])
        p = px.copy()
        p.columns = orders.columns
        sizes.append(orders)
        prices.append(p)
    size, close = pd.concat(sizes, axis=1), pd.concat(prices, axis=1)
    pf = vbt.Portfolio.from_orders(close=close, size=size, size_type="targetpercent", fees=cost, init_cash=1.0,
                                   group_by=0, cash_sharing=True, call_seq="auto", freq="1D")
    value = pf.value()
    return {combo: value[k] for k, combo in enumerate(combos)}


def hold_equity(closes: dict[str, pd.Series], cost: float = COST) -> pd.Series:
    import vectorbt as vbt

    px = pd.DataFrame(closes).dropna()
    first = ~px.index.to_period("M").duplicated()
    w = np.where(first, 1 / px.shape[1], np.nan)
    size = pd.DataFrame(np.repeat(w[:, None], px.shape[1], axis=1), index=px.index, columns=px.columns)
    pf = vbt.Portfolio.from_orders(close=px, size=size, size_type="targetpercent", fees=cost, init_cash=1.0,
                                   group_by=True, cash_sharing=True, call_seq="auto", freq="1D")
    return pf.value()


def passes(trend: pd.Series, hold: pd.Series, cut: pd.Timestamp) -> bool:
    for sl in (slice(None, cut), slice(cut, None)):
        t, h = perf_stats(trend.loc[sl]), perf_stats(hold.loc[sl])
        if None in (t["sharpe"], h["sharpe"]) or not (t["sharpe"] > h["sharpe"] and t["max_drawdown"] > h["max_drawdown"]):
            return False
    return True


def bootstrap_share(trend: pd.Series, hold: pd.Series, n: int = 1000, block: int = 20, seed: int = 7) -> float:
    """Share of block-bootstrap samples (same days for both) where the trend's Sharpe beats buy-and-hold's."""
    rt, rh = trend.pct_change().dropna(), hold.pct_change().dropna()
    idx = rt.index.intersection(rh.index)
    a, b = rt.loc[idx].to_numpy(), rh.loc[idx].to_numpy()
    rng = np.random.default_rng(seed)
    m, wins = len(a), 0
    for _ in range(n):
        starts = rng.integers(0, m - block, size=math.ceil(m / block))
        pick = (starts[:, None] + np.arange(block)).ravel()[:m]
        sa, sb = a[pick], b[pick]
        sh = [x.mean() / x.std() * math.sqrt(PERIODS) if x.std() > 0 else 0.0 for x in (sa, sb)]
        wins += sh[0] > sh[1]
    return wins / n


def verdict(pass_share: float, boot: float) -> bool:
    return pass_share >= PASS_SHARE and boot >= BOOT_SHARE


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    store = BarStore(Path(a.bars))
    closes = {c: clean(store.load("crypto", c))["close"] for c in ("BTC", "ETH")}
    cut = pd.Timestamp(cutoff_for(date.today(), get_param("validation.recent_years")))
    combos = list(itertools.product(HORIZON_SETS, VOL_TARGETS, BANDS))
    equities = run_grid(closes, combos)
    hold = hold_equity(closes)
    start = max(eq.first_valid_index() for eq in equities.values())
    hold = hold.loc[start:] / hold.loc[start:].iloc[0]
    rows, n_pass = [], 0
    for combo, eq in equities.items():
        eq = eq.loc[start:] / eq.loc[start:].iloc[0]
        ok = passes(eq, hold, cut)
        n_pass += ok
        s = perf_stats(eq)
        rows.append((combo, ok, s))
    share = n_pass / len(combos)
    boot = bootstrap_share(equities[BASELINE].loc[start:], hold)
    robust = verdict(share, boot)
    lines = [f"# Core trend robustness ({start.date()} → {hold.index[-1].date()})", "",
             f"Combinations passing (both periods, Sharpe and drawdown vs buy-and-hold): **{n_pass} / {len(combos)}** "
             f"({share * 100:.0f}%, needs ≥ {PASS_SHARE * 100:.0f}%)",
             f"Bootstrap share (trend Sharpe > buy-and-hold, 1,000 samples): **{boot * 100:.1f}%** (needs ≥ {BOOT_SHARE * 100:.0f}%)",
             f"Verdict: **{'robust' if robust else 'fragile'}**", "",
             "| Horizons | Vol target | Band | Passes | CAGR | Sharpe | Max drawdown |", "|---|---:|---:|---|---:|---:|---:|"]
    for (hz, vt, band), ok, s in rows:
        mark = " (adopted)" if (hz, vt, band) == BASELINE else ""
        lines.append(f"| {hz}{mark} | {vt:.0%} | {band:.2f} | {'yes' if ok else 'no'} | {s['cagr'] * 100:+.1f}% | "
                     f"{s['sharpe']:.2f} | {s['max_drawdown'] * 100:.1f}% |")
    h = perf_stats(hold)
    lines.append(f"| buy & hold 50/50 | | | | {h['cagr'] * 100:+.1f}% | {h['sharpe']:.2f} | {h['max_drawdown'] * 100:.1f}% |")
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
