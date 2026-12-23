"""Round 6: six ways to break the bundle, fixed in the spec before they were run. Same arguments as bundle_lab.py."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app.config import set_overrides  # noqa: E402
from app.engine.trial import flows  # noqa: E402
from scripts import bundle_lab, crypto_lab, flow_lab, intraday_lab  # noqa: E402
from scripts.account_lab import Data, costs, hold, world  # noqa: E402
from scripts.edge_stats import bill_returns, line, parts, stats  # noqa: E402
from scripts.intraday_checks import RENAMED  # noqa: E402

SHARE = 0.4


def at_time(minutes: pd.DataFrame, minute: int) -> pd.Series:
    """The last price before `minute` (minutes after midnight, New York) of every session."""
    m = minutes.index.hour * 60 + minutes.index.minute
    c = minutes["close"][m < minute]
    return c.groupby(c.index.tz_localize(None).normalize()).last()


def early_position(close_a: pd.Series, close_b: pd.Series, now_a: pd.Series, now_b: pd.Series) -> pd.Series:
    """M1's position decided from the prices `now`, with real closes for every day before."""
    a, b = close_a.pct_change(), close_b.pct_change()
    ea, eb = now_a / close_a.shift(1) - 1, now_b / close_b.shift(1) - 1
    left, first = flows.month_place(close_a.index)
    grid = [round(x * 0.001, 4) for x in range(26)]
    # the drift a fund starts the day with, then moved by today's early return
    parts_t = []
    for d in grid:
        out = flows.drift(a.fillna(0), b.fillna(0), d)
        w = (0.6 + out.where(out.abs() < d, 0.0)).shift(1).fillna(0.6)
        up = w * (1 + ea)
        parts_t.append(up / (up + (1 - w) * (1 + eb)) - 0.6)
    threshold = sum(parts_t) / len(parts_t)
    cal = flows.drift(a.fillna(0), b.fillna(0), None, 0.6, left == 1)
    w = (0.6 + cal.where(left != 1, 0.0)).shift(1).fillna(0.6)
    up = w * (1 + ea)
    now = up / (up + (1 - w) * (1 + eb)) - 0.6
    ends = (-np.sign(now)).where(left <= 5, 0.0)
    ends = ends.where(first != 1, np.sign(cal.where(left == 4)).ffill()).fillna(0.0)
    return ((-threshold / 0.015 + ends) / 2).clip(-1, 1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    names = ("prices", "vix", "archive", "bars", "unseen", "stocks", "crypto", "etfs", "members")
    for x in names:
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    fw, daily = flow_lab.World(a.prices, a.vix), bill_returns(a.etfs)
    closes, volume = crypto_lab.load(a.archive)
    old, new = intraday_lab.load(a.unseen, "QQQQ"), intraday_lab.load(a.bars, "QQQ")
    data = Data(*(str(getattr(a, x)) for x in ("stocks", "crypto", "etfs", "members")))

    def members(k: float) -> pd.DataFrame:
        early = intraday_lab.backtest(old, 1.0, intraday_lab.COST * k)["ret"]
        i2 = pd.concat([early[early.index < RENAMED], intraday_lab.backtest(new, 1.0, intraday_lab.COST * k)["ret"]])
        i2 = i2[~i2.index.duplicated(keep="last")]
        days = fw.index[(fw.index >= "2002-08-01") & (fw.index <= i2.index[-1])]
        c2 = crypto_lab.ensemble(closes, volume, daily, 2, ["BTC", "ETH"], crypto_lab.COST * k)["equity"]
        return pd.DataFrame({"C2": c2.reindex(days).pct_change(fill_method=None), "I2": i2.reindex(days) + fw.bills.reindex(days),
                             "M1": flow_lab.m1(fw, k).reindex(days), "V1": flow_lab.v1(fw, k).reindex(days)})

    def account(k: float, extra: pd.Series | None) -> pd.Series:
        set_overrides({**costs(k), "strategies.core_book.capital_pct": 90 - (100 * SHARE if extra is not None else 0)})
        w = world(data, [])
        idx = w.index[w.index <= end]
        p = w.parts if extra is None else {**w.parts, "bundle": (extra.reindex(w.index).fillna(0.0), SHARE)}
        return replace(w, parts=p, index=idx).replay(0)["equity"].pct_change().dropna()

    m = members(1)
    end = m.index[-1]
    base = account(1, None)
    rf = fw.bills.reindex(base.index)
    ref = parts(base, rf, 252)
    ok: dict[str, bool] = {}
    good = lambda p: p["older"]["sharpe"] > ref["older"]["sharpe"] and p["recent"]["sharpe"] >= ref["recent"]["sharpe"] - 0.10  # noqa: E731
    print(line("account today", ref))
    print(line("with the bundle", parts(account(1, bundle_lab.bundle(m, bundle_lab.MOVE)[0]), rf, 252)))

    res = {f"without {c}": parts(account(1, bundle_lab.bundle(m.drop(columns=c), bundle_lab.MOVE)[0]), rf, 252) for c in m}
    ok["1 leave one out"] = all(map(good, res.values()))
    near = {}
    for n in (63, 252):
        bundle_lab.LOOKBACK = n
        near[f"volatility {n} days"] = parts(account(1, bundle_lab.bundle(m, bundle_lab.MOVE)[0]), rf, 252)
    bundle_lab.LOOKBACK = 126
    same = m.notna().astype(float).div(m.notna().sum(axis=1), axis=0)
    near["equal shares"] = parts(account(1, (same * m.fillna(0.0)).sum(axis=1)), rf, 252)
    ok["2 nearby settings"] = all(map(good, near.values()))
    for n, p in {**res, **near}.items():
        print(line(f"  {n}", p), "ok" if good(p) else "NO")

    third = parts(account(3, bundle_lab.bundle(members(3), 3 * bundle_lab.MOVE)[0]), rf, 252)
    set_overrides({})
    w = world(data, [])
    spy = parts(hold(w.spy, base.index).pct_change().fillna(0.0), rf, 252)
    ok["3 triple costs"] = all(third[p]["sharpe"] > spy[p]["sharpe"] for p in ("older", "recent"))
    print(line("  ×3 costs", third), "\n" + line("  SPY", spy))

    b = bundle_lab.bundle(m, bundle_lab.MOVE)[0]["2007-06":]
    best = (b - fw.bills.reindex(b.index)).nlargest(10)
    cut = parts(b.drop(best.index), fw.bills, 252)
    ok["4 without its ten best days"] = cut["all"]["sharpe"] >= 0.5 and cut["recent"]["sharpe"] >= 0.3
    print(line("  bundle, best 10 days gone", cut), [str(d.date()) for d in best.index])

    spy_m, tlt_m = intraday_lab.load(a.bars, "SPY"), intraday_lab.load(a.bars, "TLT")
    ca, cb = fw.px["SPY"]["close"], fw.px["TLT"]["close"]
    # early moves come from the minute files alone, so both prices are on the same (unadjusted) scale
    move = {}
    for t, x in (("a", spy_m), ("b", tlt_m)):
        move[t] = at_time(x, 15 * 60 + 45) / at_time(x, 16 * 60)
    days = move["a"].index.intersection(move["b"].index).intersection(ca.index)
    close_a, close_b = ca["2002-08":].dropna(), cb["2002-08":].dropna()
    close_a = close_a.reindex(close_b.index)
    pos = early_position(close_a, close_b, close_a * move["a"].reindex(close_a.index).fillna(1), close_b * move["b"].reindex(close_a.index).fillna(1))
    late = flow_lab.m1(fw, bond="TLT", pos=pos).reindex(days)
    full = flow_lab.m1(fw, bond="TLT").reindex(days)
    s = {n: stats(r.dropna(), fw.bills, 252)["sharpe"] for n, r in (("close", full), ("15:45", late))}
    ok["5 M1 decided at 15:45"] = s["15:45"] >= 0.8 * s["close"]
    print(f"  M1 with TLT, {len(days)} days: decided at the close {s['close']:.2f}, at 15:45 {s['15:45']:.2f}")

    poor = m.copy()
    for c in ("I2", "M1"):
        poor[c] = poor[c] - fw.bills.reindex(poor.index)
    p = parts(account(1, bundle_lab.bundle(poor, bundle_lab.MOVE)[0]), rf, 252)
    ok["6 cash that earns nothing"] = good(p)
    print(line("  no interest on I2 and M1", p), "ok" if good(p) else "NO")
    for n, v in ok.items():
        print("PASS" if v else "FAIL", n)
    if a.json:
        a.json.write_text(json.dumps({"checks": ok, "leave_one_out": res, "nearby": near, "x3": third, "timing": s, "no_interest": p,
                                      "best_days_removed": cut}, indent=1, default=float))


if __name__ == "__main__":
    main()
