"""Fill a separate data dir with DEMO data produced by the real engine on synthetic prices.

Usage:  uv run python scripts/seed_demo.py --data-dir var-demo
Then:   TV2_DEMO=1 TV2_DATA_DIR=var-demo uv run uvicorn app.api:create_app --factory
The UI shows a 'DATE DEMO' banner. Symbols are fictional.
"""
from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import logging  # noqa: E402

from app import db  # noqa: E402
from app.config import get_param  # noqa: E402
from app.engine.context import build_context  # noqa: E402
from app.engine.odds import monte_carlo, setup_stats, symbol_history  # noqa: E402
from app.engine.plan import build_plan  # noqa: E402
from app.engine.portfolio_track import core_symbols  # noqa: E402
from app.engine.regime_crypto import compute_crypto_regime  # noqa: E402
from app.engine.regime_stocks import compute_stock_regime  # noqa: E402
from app.engine.scoring import decide_status, pick_odds, score_signal  # noqa: E402
from app.engine.setups import SETUPS  # noqa: E402
from app.engine.tracker import update_outcomes  # noqa: E402
from app.logs import install_logging, run_context  # noqa: E402
from app.models import Signal  # noqa: E402
from app.store import BarStore  # noqa: E402

DEMO = {
    "stocks": ["ALFA", "BOREAL", "CIRRUS", "DELTAX", "EONIX", "FJORD", "GRANIT", "HELIX"],
    "crypto": ["AURA", "BYTE", "COMET", "DUNE", "EMBER", "FLUX"],
}
LOOKBACK_SIGNALS = 90


def walk(n: int, end: date, freq: str, rng, drift=0.002, vol=0.03, start=100.0) -> pd.DataFrame:
    rets = rng.normal(drift, vol, n)
    c = start * np.cumprod(1 + rets)
    o = np.concatenate([[start], c[:-1]])
    wig = np.abs(rng.normal(0, vol / 2, n))
    idx = (pd.bdate_range(end=end, periods=n) if freq == "B" else pd.date_range(end=end, periods=n))
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) * (1 + wig), "low": np.minimum(o, c) * (1 - wig),
                         "close": c, "volume": rng.uniform(2e6, 8e6, n)}, index=idx.rename("date"))


DEMO_HEADLINES = [
    ("{sym} beats quarterly results, raises guidance", 0),
    ("Analyst upgrades {sym} to outperform", 1),
    ("{sym} announces $300M share offering", 2),
    ("{sym} expands partnership in new markets", 3),
]


def _demo_context(cand, rng, k: int):
    """Fabricated (clearly demo) news/sentiment so the UI shows every case."""
    from datetime import datetime

    now = datetime.now(UTC)
    kind = k % 7
    earnings = cand.signal_date + timedelta(days=4) if (cand.market == "stocks" and kind == 0) else None
    news = [{"title": DEMO_HEADLINES[i][0].format(sym=cand.symbol) + " (demo)", "link": "https://example.com/demo",
             "source": "Demo News", "published": (now - timedelta(hours=6 * (j + 1))).isoformat()}
            for j, i in enumerate([1, 3] if kind != 3 else [2, 0])]
    bull = 18 if kind == 1 else int(rng.integers(8, 15))
    sentiment = {"bullish": bull, "bearish": 20 - bull, "tagged": 20, "messages": 30,
                 "msgs_per_hour": 40.0 if kind == 1 else 6.0}
    return build_context(cand, earnings, news, sentiment, 10.0, 8, [])


def seed(data_dir: Path, today: date | None = None, rng_seed: int = 42) -> dict:
    today = today or date.today()
    data_dir = Path(data_dir)
    store = BarStore(data_dir / "bars")
    conn = db.connect(data_dir / "trading.db")
    rng = np.random.default_rng(rng_seed)
    settings = db.get_settings(conn)
    handler = install_logging(data_dir / "trading.db")
    log = logging.getLogger("app.pipeline")
    total = 0
    for market, freq in (("stocks", "B"), ("crypto", "D")):
        session = today if market == "stocks" else today - timedelta(days=1)
        bars = {s: walk(900, session, freq, rng) for s in DEMO[market]}
        bench_names = ["SPY", "QQQ"] if market == "stocks" else ["BTC"]
        for b in bench_names:
            bars[b] = walk(900, session, freq, rng, drift=0.0008, vol=0.01, start=400.0)
        more = np.random.default_rng(rng_seed + 1)               # the portfolios' funds; their own numbers, the signals stay the same
        for s in core_symbols()[market]:
            if s not in bars:
                store.save(market, s, walk(900, session, freq, more, drift=0.0004, vol=0.0002 if s == "BIL" else 0.008))
        for s, df in bars.items():
            store.save(market, s, df)
        if market == "stocks":
            idx = pd.bdate_range(end=session, periods=30)
            breadth = pd.DataFrame({"Breadth_Index_8MA": 0.62, "Breadth_200MA_Trend": 1}, index=idx)
            uptrend = pd.DataFrame({"ratio": 0.33, "ma_10": 0.33, "trend": "up"}, index=idx)
            vix = pd.Series(15.5, index=idx)
            regime = compute_stock_regime(breadth, uptrend, bars["SPY"], bars["QQQ"], vix, as_of=session)
        else:
            db.add_dominance(conn, session - timedelta(days=7), 58.4)
            db.add_dominance(conn, session, 57.6)
            alts = {s: bars[s] for s in DEMO[market]}
            regime = compute_crypto_regime(bars["BTC"], alts, db.dominance_history(conn), {"BTC": 0.00006},
                                           as_of=session)
        db.save_regime(conn, regime)
        run_id = db.start_run(conn, market, session)
        ctx = run_context(market, run_id)
        ctx.__enter__()
        log.info("run started: %s session %s (DEMO)", market, session)
        log.warning("bars failed for DEMOFAIL: HTTPError 429 Too Many Requests (demo)")
        histories = [(s, bars[s]) for s in DEMO[market]]
        for name in SETUPS:
            db.save_setup_stats(conn, market, name, setup_stats(histories, name, market, bars[bench_names[0]]))
        p = get_param("odds")
        for sym in DEMO[market]:
            df = bars[sym]
            for name, setup in SETUPS.items():
                sig = setup.signals(df, market).to_numpy()
                for i in np.flatnonzero(sig[-LOOKBACK_SIGNALS:]) + len(df) - LOOKBACK_SIGNALS:
                    hist = df.iloc[: i + 1]
                    cand = setup.candidate(hist, len(hist) - 1, sym, market)
                    plan, sizing = build_plan(cand, regime, settings["capital"], settings["risk_pct"])
                    odds_sym = symbol_history(hist, name, market)
                    odds_sym.mc_target_first = monte_carlo(hist, plan.entry, plan.stop, plan.target_2r,
                                                           p["max_bars"], 2000, p["mc_lookback"], p["mc_seed"])
                    odds_setup = db.get_setup_stats(conn, market, name, "all")
                    chosen = pick_odds(odds_sym, odds_setup, market)
                    context, vetoes, pts = _demo_context(cand, rng, total)
                    score, br = score_signal(cand, float(rng.uniform(0.3, 1.0)), chosen, regime, market,
                                             sentiment=pts)
                    status, reasons = decide_status(score, chosen, regime, vetoes)
                    if status is None:
                        continue
                    db.upsert_signal(conn, run_id, Signal(cand, plan, odds_sym, odds_setup, score, br, status,
                                                          reasons, context=context, vetoed=bool(vetoes),
                                                          sizing=sizing))
                    total += 1
        db.finish_run(conn, run_id, "ok", {"session_date": session.isoformat(), "universe": len(DEMO[market]),
                                           "failed_symbols": ["DEMOFAIL"], "demo": True})
        log.info("run finished: %s (DEMO)", market)
        ctx.__exit__(None, None, None)
    update_outcomes(conn, store, {"stocks": get_param("costs.stocks"), "crypto": get_param("costs.crypto")})
    conn.close()
    logging.getLogger().removeHandler(handler)
    return {"signals": total}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="var-demo")
    args = ap.parse_args()
    print(seed(Path(args.data_dir)))
