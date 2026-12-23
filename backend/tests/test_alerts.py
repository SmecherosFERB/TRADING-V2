"""Phone alerts through ntfy and the stale-data alarm (design 2026-12-23, G6)."""
from datetime import date

from app import alerts
from app.config import set_overrides


class FakeNtfy:
    def __init__(self):
        self.sent = []

    def post(self, url, data=None, headers=None, timeout=None):
        self.sent.append((url, data.decode(), headers))

        class R:
            status_code = 200
        return R()


def test_stale_data_counts_the_sessions_the_newest_bar_is_behind():
    assert alerts.sessions_behind(date(2026, 12, 18), date(2026, 12, 18), "stocks") == 0
    assert alerts.sessions_behind(date(2026, 12, 14), date(2026, 12, 18), "stocks") == 4       # Mon → Fri
    assert alerts.sessions_behind(date(2026, 12, 15), date(2026, 12, 18), "crypto") == 3
    assert alerts.is_stale(date(2026, 12, 14), date(2026, 12, 18), "stocks") is True            # more than 3
    assert alerts.is_stale(date(2026, 12, 15), date(2026, 12, 18), "stocks") is False
    assert alerts.is_stale(date(2026, 12, 15), date(2026, 12, 18), "crypto") is True            # more than 2


def test_nothing_is_sent_until_you_choose_a_topic():
    fake = FakeNtfy()
    assert alerts.send("Title", "Body", session=fake) is False and fake.sent == []


def test_the_run_alert_lists_buys_sells_and_problems_and_goes_to_your_topic_only():
    set_overrides({"alerts.ntfy_topic": "my-secret-topic-123"})
    try:
        fake = FakeNtfy()
        text = alerts.run_message("stocks", buys=["NVDA", "AMD"], sells=2, stale=None, error=None)
        assert text == ("US stocks run done. BUY: NVDA, AMD. 2 new SELL or review alerts on your positions. "
                        "Open the app for the details.")
        assert alerts.send("TRADING-V2", text, priority="high", session=fake) is True
        url, body, headers = fake.sent[0]
        assert url == "https://ntfy.sh/my-secret-topic-123" and body == text
        assert headers["Title"] == "TRADING-V2" and headers["Priority"] == "high"
        bad = alerts.run_message("crypto", buys=[], sells=0, stale="newest BTC bar is from 2026-12-15 (3 days behind)",
                                 error="TimeoutError: binance")
        assert bad.startswith("Crypto run FAILED: TimeoutError: binance.") and "STALE DATA" in bad
        assert alerts.run_message("stocks", [], 0, None, None) is None                        # nothing to say: no push
    finally:
        set_overrides({})


def test_the_test_alert_endpoint_needs_a_topic_and_reports_a_refusal(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import create_app
    from app.scheduler import Runner

    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    assert client.post("/api/alerts/test").status_code == 400
    client.put("/api/admin/settings", json={"alerts.ntfy_topic": "my-secret-topic-123"})
    sent = []
    monkeypatch.setattr("app.alerts.send", lambda title, msg, **kw: sent.append(msg) or True)
    assert client.post("/api/alerts/test").json() == {"sent": True} and sent[0].startswith("Test alert")
    monkeypatch.setattr("app.alerts.send", lambda title, msg, **kw: False)
    assert client.post("/api/alerts/test").status_code == 502


def test_a_price_source_disagreement_is_pushed():
    text = alerts.run_message("stocks", [], 0, None, None, mismatch=["SPY 2026-12-21: 105 here vs 99 elsewhere (+6.06%)", "AAPL …"])
    assert "PRICE SOURCES DISAGREE: SPY 2026-12-21: 105 here vs 99 elsewhere (+6.06%) (+1 more)." in text
