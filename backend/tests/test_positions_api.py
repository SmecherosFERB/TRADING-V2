from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import db
from app.api import create_app
from app.scheduler import Runner
from tests.test_db import make_signal


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr("app.api.fetch_profile", lambda s: {"sector": "Technology"})
    app = create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda market: None))
    conn = db.connect(tmp_path / "trading.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    ids = [db.upsert_signal(conn, run, make_signal(s)) for s in ("AAA", "BBB")]
    return TestClient(app), conn, ids


def test_add_list_close_roundtrip(setup):
    client, conn, (a, _b) = setup
    r = client.post("/api/positions", json={"signal_id": a, "entry": 100.5, "qty": 19, "opened_at": "2026-12-02"})
    assert r.status_code == 200
    pid = r.json()["id"]
    data = client.get("/api/positions").json()
    o = data["open"][0]
    assert o["symbol"] == "AAA" and o["initial_stop"] == 94.9 and o["target"] == 110.2 and o["sector"] == "Technology"
    assert data["risk"]["open_risk"] == pytest.approx((100.5 - 94.9) * 19, abs=0.01)
    assert data["risk"]["max_pct"] == 7.5 and data["risk"]["positions"] == 1   # 3 strategies × their own 2.5%
    assert client.patch(f"/api/positions/{pid}", json={"stop": 99.0}).json()["stop"] == 99.0
    assert client.patch(f"/api/positions/{pid}", json={"stop": 0}).status_code == 422
    c = client.post(f"/api/positions/{pid}/close", json={"exit_price": 110.2, "closed_at": "2026-12-08"})
    assert c.status_code == 200
    data = client.get("/api/positions").json()
    assert data["open"] == [] and data["closed"][0]["r_now"] > 0 and data["summary"]["n"] == 1


def test_add_errors(setup):
    client, conn, (a, b) = setup
    body = {"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"}
    assert client.post("/api/positions", json=body).status_code == 200
    r = client.post("/api/positions", json=body)
    assert r.status_code == 409 and r.json()["detail"] == "Position already recorded for this signal"
    assert client.post("/api/positions", json={**body, "signal_id": 999}).status_code == 404
    assert client.post("/api/positions", json={**body, "signal_id": b, "qty": 0}).status_code == 422


def test_duplicate_symbol_conflict(setup):
    client, conn, (a, _b) = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 2))
    other = db.upsert_signal(conn, run, make_signal("AAA", d=date(2026, 12, 2)))
    client.post("/api/positions", json={"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"})
    r = client.post("/api/positions", json={"signal_id": other, "entry": 100, "qty": 10, "opened_at": "2026-12-03"})
    assert r.status_code == 409 and r.json()["detail"] == "Already holding AAA"


def test_signals_have_action_now(setup):
    client, conn, (a, _b) = setup
    rows = client.get("/api/signals").json()
    assert {r["action_now"]["action"] for r in rows} == {"buy"}
    client.post("/api/positions", json={"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"})
    detail = client.get(f"/api/signals/{a}").json()
    assert detail["action_now"] == {"action": "wait", "qty": 0, "risk_amount": 0.0, "reasons": ["Already holding AAA"]}


def test_dismiss_alert_and_close_clears_action_needed(setup):
    client, conn, (a, _b) = setup
    pid = client.post("/api/positions", json={"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"}).json()["id"]
    db.add_alert(conn, pid, {"kind": "bad_news", "key": "k", "level": "review", "text": "Review — news"})
    aid = client.get("/api/positions").json()["open"][0]["alerts"][0]["id"]
    assert client.post(f"/api/positions/{pid}/alerts/{aid}/dismiss").status_code == 200
    assert client.get("/api/positions").json()["open"][0]["alerts"] == []
    db.add_alert(conn, pid, {"kind": "offering", "key": "k2", "level": "sell", "text": "SELL — share offering"})
    client.post(f"/api/positions/{pid}/close", json={"exit_price": 101, "closed_at": "2026-12-04"})
    assert client.get("/api/positions").json()["open"] == []



def test_entry_and_date_validation(setup):
    client, conn, (a, _b) = setup
    body = {"signal_id": a, "entry": 94.0, "qty": 10, "opened_at": "2026-12-02"}
    r = client.post("/api/positions", json=body)
    assert r.status_code == 422 and r.json()["detail"] == "Entry must be above the stop (94.90)"
    r = client.post("/api/positions", json={**body, "entry": 100, "opened_at": "2026-11-20"})
    assert r.status_code == 422 and r.json()["detail"] == "The buy date cannot be before the signal date (2026-12-01)"
    r = client.post("/api/positions", json={**body, "entry": 100, "opened_at": "2099-01-01"})
    assert r.status_code == 422 and r.json()["detail"] == "The buy date cannot be in the future"


def test_delete_mistaken_position(setup):
    client, conn, (a, _b) = setup
    pid = client.post("/api/positions", json={"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"}).json()["id"]
    db.add_alert(conn, pid, {"kind": "bad_news", "key": "k", "level": "review", "text": "x"})
    assert client.delete(f"/api/positions/{pid}").status_code == 200
    assert client.get("/api/positions").json()["open"] == []
    assert client.post("/api/positions", json={"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"}).status_code == 200
    assert client.delete("/api/positions/999").status_code == 404


def test_short_position_validation_and_direction(setup):
    client, conn, _ids = setup
    from app.models import Candidate, OddsResult, Signal, TradePlan

    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    c = Candidate("SHRT", "stocks", "breakdown", date(2026, 12, 1), "next_open", 100.0, 104.0, 2.0, 0.8, {}, 5e7, direction="short")
    sid = db.upsert_signal(conn, run, Signal(c, TradePlan(100.0, 104.1, 91.8, 87.7, 12, 49.2, 1200.0),
                                             OddsResult(12, 0.5, 1.8, 0.3, False), None, 72.0, {}, "watch", ["x"],
                                             direction="short"))
    r = client.post("/api/positions", json={"signal_id": sid, "entry": 105.0, "qty": 10, "opened_at": "2026-12-02"})
    assert r.status_code == 422 and r.json()["detail"] == "Entry must be below the stop (104.10) for a short"
    r = client.post("/api/positions", json={"signal_id": sid, "entry": 99.5, "qty": 10, "opened_at": "2026-12-02"})
    assert r.status_code == 200 and r.json()["direction"] == "short"


def test_closed_position_stop_is_frozen_and_its_bars_are_not_read(setup, monkeypatch):
    client, conn, (a, _b) = setup
    pid = client.post("/api/positions", json={"signal_id": a, "entry": 100.5, "qty": 19, "opened_at": "2026-12-02"}).json()["id"]
    client.post(f"/api/positions/{pid}/close", json={"exit_price": 110.2, "closed_at": "2026-12-08"})
    assert client.patch(f"/api/positions/{pid}", json={"stop": 99.0}).status_code == 409
    loads = []
    import app.store as store_mod
    real = store_mod.BarStore.load
    monkeypatch.setattr(store_mod.BarStore, "load", lambda self, m, s: loads.append(s) or real(self, m, s))
    data = client.get("/api/positions").json()
    assert data["closed"][0]["r_now"] > 0 and loads == []


def test_portfolio_risk_endpoint(setup, tmp_path):
    import numpy as np
    import pandas as pd

    from app.store import BarStore

    client, conn, (a, b) = setup
    store = BarStore(tmp_path / "bars")
    rng = np.random.default_rng(1)
    idx = pd.bdate_range(end="2026-12-01", periods=150, name="date")
    common = rng.normal(0, 0.02, 150)
    for sym, noise in (("AAA", 0.002), ("BBB", 0.002)):
        close = 100 * np.exp(np.cumsum(common + rng.normal(0, noise, 150)))
        store.save("stocks", sym, pd.DataFrame({"open": close, "high": close, "low": close, "close": close,
                                                "volume": 1e6}, index=idx))
    client.post("/api/positions", json={"signal_id": a, "entry": 100.5, "qty": 19, "opened_at": "2026-12-02"})
    d = client.get("/api/portfolio/risk").json()
    assert d["vol_pct"] > 0 and d["positions"][0]["symbol"] == "AAA" and abs(d["positions"][0]["risk_share"] - 1) < 1e-9
    bbb = next(c for c in d["candidates"] if c["symbol"] == "BBB")         # today's BBB BUY moves with AAA
    assert bbb["with"] == "AAA" and bbb["warn"] is True and bbb["signal_id"] == b


def test_account_value_history_from_recorded_positions(setup, tmp_path):
    import pandas as pd

    from app.store import BarStore

    client, conn, (a, b) = setup
    db.put_settings(conn, {"capital": 10000})
    empty = client.get("/api/account/equity").json()
    assert empty["value"] == 10000 and empty["points"] == [] and empty["positions_open"] == 0
    idx = pd.date_range("2026-12-02", periods=3, freq="B", name="date")
    BarStore(tmp_path / "bars").save("stocks", "AAA", pd.DataFrame(
        {"open": 100.0, "high": 100.0, "low": 100.0, "close": [100.0, 104.0, 110.0], "volume": 1e6}, index=idx))
    client.post("/api/positions", json={"signal_id": a, "entry": 100.0, "qty": 10, "opened_at": "2026-12-02"})
    d = client.get("/api/account/equity").json()
    assert [p["v"] for p in d["points"]] == [10000, 10040, 10100]
    assert d["value"] == 10100 and d["change_day"] == 60 and d["open_pnl"] == 100 and d["positions_open"] == 1
    assert d["open_risk_pct"] == pytest.approx((100 - 94.9) * 10 / 10000 * 100, abs=0.01)


def test_after_tax_estimate_and_each_buys_real_costs(setup):
    client, conn, (a, _b) = setup
    db.put_settings(conn, {"capital": 10000})
    client.put("/api/admin/settings", json={"account.tax_pct_stocks": 10, "account.tax_pct_crypto": 16,
                                            "costs.fx_pct": 0.25, "costs.per_order_usd": 2})
    pid = client.post("/api/positions", json={"signal_id": a, "entry": 100.0, "qty": 10, "opened_at": "2026-12-02"}).json()["id"]
    client.post(f"/api/positions/{pid}/close", json={"exit_price": 120.0, "closed_at": "2026-12-04"})
    d = client.get("/api/account/equity").json()
    assert d["realized_pnl"] == 200 and d["tax"]["stocks_pct"] == 10 and d["after_tax_value"] == 10200 - 20   # a stock: 10%
    s = client.get(f"/api/signals/{a}").json()
    c = s["costs_now"]
    value = s["plan_now"]["qty"] * s["entry"]
    assert c["fees_usd"] == 4 and c["fx_usd"] == pytest.approx(round(value * 0.005, 2), abs=0.01)


def test_a_signal_bought_after_the_last_close_shows_no_profit_or_loss_yet(setup, tmp_path):
    import pandas as pd

    from app.store import BarStore

    client, conn, (a, _b) = setup
    db.put_settings(conn, {"capital": 10000})
    idx = pd.date_range("2026-12-01", periods=2, freq="B", name="date")
    BarStore(tmp_path / "bars").save("stocks", "AAA", pd.DataFrame(
        {"open": 90.0, "high": 90.0, "low": 90.0, "close": [90.0, 90.0], "volume": 1e6}, index=idx))
    client.post("/api/positions", json={"signal_id": a, "entry": 100.0, "qty": 10, "opened_at": "2026-12-03"})
    d = client.get("/api/account/equity").json()
    assert d["value"] == 10000 and d["open_pnl"] == 0
    p = client.get("/api/positions").json()["open"][0]
    assert p["pnl_now"] is None and p["last"] is None
