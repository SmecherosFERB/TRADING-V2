from datetime import UTC, date, datetime

import pandas as pd
from fastapi.testclient import TestClient

from app import db
from app.api import create_app
from app.export import export_filename, fmt_px, render_signal_markdown
from app.models import RegimeResult, TradeOutcome
from app.scheduler import Runner
from app.store import BarStore
from tests.factories import make_bars
from tests.test_db import make_signal

NOW = datetime(2026, 12, 3, 9, 0, tzinfo=UTC)
HEADINGS = ["## Request", "## Signal", "## Trade plan", "## Historical odds", "## Tracked outcome",
            "## Market regime", "## News & sentiment", "## Price data", "## How this app works"]


def stored_signal(conn, symbol="NVDA", market="stocks", d=date(2026, 12, 1)):
    run = db.start_run(conn, market, d)
    s = make_signal(symbol, d=d, market=market)
    s.context = {"earnings_date": "2027-02-25", "earnings_in_days": 57, "unavailable": [], "vetoed": False,
                 "news": [{"title": "NVDA unveils new chip", "link": "https://e/1", "source": "Yahoo Finance",
                           "published": "2026-11-30T10:00:00+00:00", "tags": ["fda"]}],
                 "sentiment": {"bullish_pct": 0.6, "tagged": 20, "msgs_per_hour": 4.0, "baseline": 5.0,
                               "crowded": False, "label": "neutral"}}
    sid = db.upsert_signal(conn, run, s)
    db.save_regime(conn, RegimeResult(market, d, 66, "Risk-on", 65.6, "yes", "high",
                                      {"trend": {"score": 75, "weight": 25, "detail": "SPY 75/100"}}))
    db.update_outcome(conn, sid, TradeOutcome("open", date(2026, 12, 2), 100, None, None, None, 0.4, -0.2, 1))
    return db.get_signal(conn, sid)


def bars_until(end, n=300, extra=0):
    b = make_bars([100 + i * 0.2 for i in range(n + extra)])
    b.index = pd.bdate_range(end=pd.Timestamp(end) + pd.offsets.BDay(extra), periods=n + extra, name="date")
    return b


def test_sections_in_order(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    md = render_signal_markdown(s, bars_until("2026-12-01"), db.regime_on(conn, "stocks", date(2026, 12, 1)),
                                NOW, "dev")
    pos = [md.index(h) for h in HEADINGS]
    assert pos == sorted(pos)
    assert "NVDA" in md and fmt_px(s["stop"]) in md and "NVDA unveils new chip" in md and "Monte Carlo" in md
    assert "SPY 75/100" in md and "Earnings" in md


def test_bars_truncated_at_signal_date_and_120_rows(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    md = render_signal_markdown(s, bars_until("2026-12-01", extra=10), None, NOW, "dev")
    rows = [ln for ln in md.split("## Price data")[1].splitlines() if ln.startswith("| 20")]
    assert len(rows) == 120
    assert max(r.split("|")[1].strip() for r in rows) == "2026-12-01"


def test_missing_bars_context_regime_outcome(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    s["context"], s["outcome"] = None, None
    md = render_signal_markdown(s, None, None, NOW, "dev")
    for text in ("Price history not available", "No news/sentiment recorded", "Regime not available",
                 "Not tracked"):
        assert text in md


def test_filename_and_crypto(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    assert export_filename({"symbol": "BRK.B", "setup": "vcp", "signal_date": "2026-12-01"}) == \
        "TRADING-V2_BRK.B_vcp_2026-12-01.md"
    s = stored_signal(conn, "SOL", "crypto")
    s["context"]["earnings_date"] = None
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")
    assert "Earnings" not in md.split("## News & sentiment")[1].split("## Price data")[0]


def test_small_prices():
    assert fmt_px(0.0000123456) == "0.0000123456"
    assert fmt_px(60430.41) == "60,430.41"
    assert fmt_px(351.194) == "351.19"


def test_export_endpoint(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    conn = db.connect(tmp_path / "trading.db")
    s = stored_signal(conn)
    BarStore(tmp_path / "bars").save("stocks", "NVDA", bars_until("2026-12-01"))
    r = client.get(f"/api/signals/{s['id']}/export.md")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    assert 'filename="TRADING-V2_NVDA_vcp_2026-12-01.md"' in r.headers["content-disposition"]
    assert "## Price data" in r.text and "| 2026-12-01" in r.text
    assert client.get("/api/signals/9999/export.md").status_code == 404
