from datetime import date

from app import db
from scripts.seed_demo import seed


def test_seed_demo_produces_regimes_signals_and_outcomes(tmp_path):
    summary = seed(tmp_path, today=date(2026, 12, 1))
    conn = db.connect(tmp_path / "trading.db")
    assert db.latest_regime(conn, "stocks") is not None
    assert db.latest_regime(conn, "crypto") is not None
    sigs = db.list_signals(conn)
    assert len(sigs) >= 5
    assert len({s["status"] for s in sigs}) >= 2
    closed = [r for r in db.closed_outcomes(conn) if r["state"] in ("target", "stop", "expired")]
    assert len(closed) >= 3
    assert summary["signals"] == len(sigs)
    assert len(db.query_logs(conn)) > 0
    assert any(s["vetoed"] and s["context"] for s in sigs)
    assert any((s["context"] or {}).get("sentiment", {}) and s["context"]["sentiment"]["crowded"] for s in sigs)
