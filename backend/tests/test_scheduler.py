import threading
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app import db
from app.scheduler import Runner, catch_up

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=ZoneInfo("UTC"))


class FakeRunner:
    def __init__(self):
        self.started = []

    def start(self, market):
        self.started.append(market)
        return True


def test_catch_up_starts_stale_market_only(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    rid = db.start_run(conn, "stocks", date(2026, 12, 1))  # last completed NYSE session at NOW
    db.finish_run(conn, rid, "ok", {})
    rid = db.start_run(conn, "crypto", date(2026, 11, 29))  # stale: should be 2026-12-01
    db.finish_run(conn, rid, "ok", {})
    r = FakeRunner()
    catch_up(r, conn, NOW)
    assert r.started == ["crypto"]


def test_runner_rejects_concurrent_start():
    gate = threading.Event()
    calls = []

    def work(market):
        calls.append(market)
        gate.wait(2)

    runner = Runner(lambda market: None, work=work)
    assert runner.start("stocks") is True
    time.sleep(0.05)
    assert runner.running()["stocks"] is True
    assert runner.start("stocks") is False
    assert runner.start("crypto") is True
    gate.set()
    time.sleep(0.1)
    assert runner.running() == {"stocks": False, "crypto": False}
    assert sorted(calls) == ["crypto", "stocks"]


def test_scheduler_has_hourly_catch_up_job(tmp_path):
    from app.scheduler import setup_scheduler

    r = FakeRunner()
    sched = setup_scheduler(r, lambda: db.connect(tmp_path / "t.db"))
    jobs = {j.id: j for j in sched.get_jobs()}
    assert set(jobs) == {"stocks", "crypto", "catch_up", "alerts"}
    jobs["catch_up"].func(*jobs["catch_up"].args)
    assert sorted(r.started) == ["crypto", "stocks"]  # empty db -> both stale


def test_reschedule_moves_job_time(tmp_path):
    from app.config import set_overrides
    from app.scheduler import reschedule, setup_scheduler

    sched = setup_scheduler(FakeRunner(), lambda: db.connect(tmp_path / "t.db"))
    set_overrides({"schedule.crypto.hour": 3, "schedule.crypto.minute": 7})
    reschedule(sched)
    trig = str(sched.get_job("crypto").trigger)
    assert "hour='3'" in trig and "minute='7'" in trig


def test_catch_up_reruns_an_incomplete_session_at_most_three_times(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    rid = db.start_run(conn, "crypto", date(2026, 12, 1))
    db.finish_run(conn, rid, "ok", {})
    rid = db.start_run(conn, "stocks", date(2026, 12, 1))
    db.finish_run(conn, rid, "ok", {"bars": {"incomplete": True}})
    r = FakeRunner()
    catch_up(r, conn, NOW)
    assert r.started == ["stocks"]                       # many symbols were skipped: try the session again
    for _ in range(2):
        rid = db.start_run(conn, "stocks", date(2026, 12, 1))
        db.finish_run(conn, rid, "ok", {"bars": {"incomplete": True}})
    r2 = FakeRunner()
    catch_up(r2, conn, NOW)
    assert r2.started == []                              # three runs for this session: stop retrying


def test_the_next_stocks_run_skips_the_days_new_york_is_closed():
    from types import SimpleNamespace

    from apscheduler.triggers.cron import CronTrigger

    from app.scheduler import next_run
    from app.store import NY
    trigger = CronTrigger(day_of_week="mon-fri", hour=16, minute=20, timezone=NY)
    christmas = datetime(2026, 12, 25, 16, 20, tzinfo=NY)                       # a Friday
    assert next_run(SimpleNamespace(id="stocks", next_run_time=christmas, trigger=trigger)) == datetime(2026, 12, 28, 16, 20, tzinfo=NY)
    assert next_run(SimpleNamespace(id="crypto", next_run_time=christmas, trigger=trigger)) == christmas
    assert next_run(SimpleNamespace(id="stocks", next_run_time=None, trigger=trigger)) is None
