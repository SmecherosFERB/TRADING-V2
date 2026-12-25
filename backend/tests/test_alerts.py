"""Phone alerts through ntfy and the stale-data alarm (design 2026-12-23, G6)."""
from datetime import UTC, date, datetime, timedelta

import pytest

from app import alerts, db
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


class Down(FakeNtfy):
    def __init__(self):
        super().__init__()
        self.down = True

    def post(self, *a, **kw):
        if self.down:
            raise alerts.requests.ConnectionError
        return super().post(*a, **kw)


NOON, NIGHT = (datetime(2026, 12, 23, h, 15).astimezone() for h in (12, 2))


@pytest.fixture
def conn(tmp_path):
    set_overrides({"alerts.ntfy_topic": "t"})
    c = db.connect(tmp_path / "t.db")
    yield c
    c.close()
    set_overrides({})


def test_an_alert_that_cannot_go_out_waits_and_goes_with_the_next(conn):
    ntfy = Down()
    assert alerts.deliver(conn, NOON, "Trades to place", session=ntfy) is False
    ntfy.down = False
    assert alerts.deliver(conn, NOON + timedelta(minutes=10), session=ntfy) is True
    assert [x[1] for x in ntfy.sent] == ["Trades to place"]
    assert alerts.deliver(conn, NOON + timedelta(minutes=20), session=ntfy) is False and len(ntfy.sent) == 1      # once


def test_a_day_old_alert_is_not_news_any_more(conn):
    ntfy = Down()
    alerts.deliver(conn, NOON, "old", session=ntfy)
    ntfy.down = False
    assert alerts.deliver(conn, NOON + timedelta(hours=25), session=ntfy) is False and ntfy.sent == []


def test_the_night_is_quiet_and_the_morning_tells_all_at_once(conn):
    ntfy = FakeNtfy()
    alerts.deliver(conn, NIGHT, "one", session=ntfy)
    alerts.deliver(conn, NIGHT + timedelta(hours=1), "two", "high", session=ntfy)
    assert ntfy.sent == []
    assert alerts.deliver(conn, NIGHT.replace(hour=8, minute=0), session=ntfy) is True
    assert ntfy.sent[0][1] == "one\ntwo" and ntfy.sent[0][2]["Priority"] == "high"
    set_overrides({"alerts.ntfy_topic": "t", "alerts.quiet": False})
    assert alerts.deliver(conn, NIGHT, "three", session=ntfy) is True


def test_a_source_that_is_down_all_day_is_told_once_and_so_is_its_return(conn):
    ntfy = FakeNtfy()
    for hour in range(5):
        alerts.after_run(conn, "stocks", None, "ConnectionError: yahoo", now=NOON + timedelta(hours=hour), session=ntfy)
    assert len(ntfy.sent) == 1 and "FAILED" in ntfy.sent[0][1]
    alerts.after_run(conn, "stocks", {}, None, now=NOON + timedelta(hours=6), session=ntfy)
    alerts.after_run(conn, "stocks", {}, None, now=NOON + timedelta(hours=7), session=ntfy)
    assert [x[1] for x in ntfy.sent[1:]] == ["US stocks run works again."]
    alerts.after_run(conn, "stocks", None, "again", now=NOON + timedelta(hours=8), session=ntfy)                     # a new failure is news
    assert len(ntfy.sent) == 3


def test_a_repeated_run_does_not_repeat_its_buys(conn, monkeypatch):
    rows = [{"symbol": "NVDA", "action_now": {"action": "buy"}}]
    monkeypatch.setattr("app.db.latest_signal_date", lambda *a: date(2026, 12, 23))
    monkeypatch.setattr("app.engine.actions.apply_limits", lambda *a, **k: rows)
    ntfy = FakeNtfy()
    alerts.after_run(conn, "stocks", {}, None, now=NOON, session=ntfy)
    alerts.after_run(conn, "stocks", {}, None, now=NOON, session=ntfy)
    rows.append({"symbol": "AMD", "action_now": {"action": "buy"}})
    alerts.after_run(conn, "stocks", {}, None, now=NOON, session=ntfy)
    assert ["BUY: NVDA." in ntfy.sent[0][1], "BUY: AMD." in ntfy.sent[1][1], len(ntfy.sent)] == [True, True, 2]


def test_a_run_that_never_ends_is_told_once(conn):
    ntfy = FakeNtfy()
    db.start_run(conn, "crypto", date(2026, 12, 23))
    now = datetime.now(UTC)
    set_overrides({"alerts.ntfy_topic": "t", "alerts.quiet": False})
    alerts.stuck(conn, now + timedelta(hours=1), ntfy)
    assert ntfy.sent == []
    for h in (5, 6):
        alerts.stuck(conn, now + timedelta(hours=h), ntfy)
    assert len(ntfy.sent) == 1 and "probably stuck" in ntfy.sent[0][1]


def test_three_days_without_a_backup_are_told_once(conn, tmp_path):
    from app import backup
    ntfy = FakeNtfy()
    set_overrides({"alerts.ntfy_topic": "t", "alerts.quiet": False})
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)
    (tmp_path / "backups").mkdir()
    (tmp_path / "backups" / backup.name_of(now, "daily")).write_bytes(b"x")
    alerts.no_backup(conn, tmp_path, "No space left on device", now + timedelta(days=2), ntfy)
    assert ntfy.sent == []
    for h in (0, 1, 30):
        alerts.no_backup(conn, tmp_path, "No space left on device", now + timedelta(days=3, hours=h), ntfy)
    assert len(ntfy.sent) == 1 and "No daily backup since Dec 24: No space left on device" in ntfy.sent[0][1]


def test_a_failed_backup_job_reports_and_does_not_raise(conn, tmp_path, monkeypatch):
    from app import backup, scheduler
    told = []
    monkeypatch.setattr(backup, "daily", lambda data, now: (_ for _ in ()).throw(OSError("disk full")))
    monkeypatch.setattr(alerts, "no_backup", lambda c, data, why: told.append(why))
    scheduler._backup_job(tmp_path, lambda: conn)
    assert told == ["disk full"]


def test_saturdays_summary_is_told_once_and_only_in_percent(conn, monkeypatch):
    from app.engine import account_now, ahead
    account = {"since": "2026-10-01", "positions_open": 3, "total_pct": 4.44, "spy": {"return_pct": -2.0, "points": []}, "points": [], "money": []}
    monkeypatch.setattr(account_now, "account_now", lambda *_: account)
    monkeypatch.setattr(account_now, "last_week", lambda _: {"account": 0.81, "spy": -1.2})
    monkeypatch.setattr(ahead, "next_checks", lambda _: {"core_book": "2026-12-31", "crypto_trend": "2027-01-10"})
    ntfy, saturday = FakeNtfy(), datetime(2026, 12, 26, 12, tzinfo=UTC)
    assert alerts.weekly(conn, None, saturday - timedelta(days=1), ntfy) is False                       # Friday
    assert alerts.weekly(conn, None, saturday, ntfy) is True
    assert ntfy.sent[0][1] == "Your week: +0.8%, SPY −1.2%. Since Oct 1, 2026: +4.4%, SPY −2.0%. Coming: Core book check on Thursday."
    assert alerts.weekly(conn, None, saturday + timedelta(hours=2), ntfy) is False and len(ntfy.sent) == 1
    account["positions_open"] = 0                                                                       # nothing of yours to tell
    assert alerts.weekly(conn, None, saturday + timedelta(days=7), ntfy) is False
    account["positions_open"] = 3
    set_overrides({"alerts.ntfy_topic": "t", "alerts.weekly": False})
    assert alerts.weekly(conn, None, saturday + timedelta(days=7), ntfy) is False


def test_a_run_that_failed_still_tells_the_trades(conn, monkeypatch):
    waiting = ["sell GLD; buy SPY", None]
    monkeypatch.setattr(alerts, "new_trades", lambda *a: waiting.pop(0))
    monkeypatch.setattr(alerts, "forgotten_trades", lambda *a: None)
    ntfy = FakeNtfy()
    for hour in range(2):
        alerts.after_run(conn, "stocks", None, "KeyError: news", object(), NOON + timedelta(hours=hour), ntfy)
    assert len(ntfy.sent) == 1 and "FAILED" in ntfy.sent[0][1] and "Portfolio trades to place: sell GLD; buy SPY." in ntfy.sent[0][1]
