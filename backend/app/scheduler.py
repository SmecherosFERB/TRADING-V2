"""Background run control (one run per market at a time) and daily schedules with catch-up."""
from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app import db
from app.config import get_param
from app.models import MARKETS, Market
from app.store import NY, _nyse, last_completed_session

log = logging.getLogger(__name__)


def give_memory_back() -> None:
    """A run holds years of prices for 1,800 stocks; afterwards Python and Arrow would keep that memory for themselves."""
    import ctypes
    import gc

    import pyarrow as pa

    gc.collect()
    pa.default_memory_pool().release_unused()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):                # not Linux with glibc
        pass


class Runner:
    def __init__(self, ctx_factory: Callable, work: Callable[[str], object] | None = None):
        self.ctx_factory = ctx_factory
        self._work = work or self._run
        self._locks = {m: threading.Lock() for m in MARKETS}

    def _run(self, market: Market) -> None:
        from app.engine.pipeline import run_market

        ctx = self.ctx_factory(market)
        summary, error = None, None
        try:
            try:
                summary = run_market(market, ctx)
            except Exception as e:
                error = f"{type(e).__name__}: {e}"[:200]
                raise
            finally:
                try:
                    from app.alerts import after_run

                    after_run(ctx.conn, market, summary, error, ctx.store)   # phone alert, when a topic is set (never fails the run)
                except Exception:  # noqa: BLE001
                    log.exception("alert failed")
            try:
                from app.alpaca import after_run_portfolios

                after_run_portfolios(ctx.conn, ctx.store)   # portfolio rebalances on Alpaca paper, when on
            except Exception:  # noqa: BLE001 - never fails the run
                log.exception("Alpaca: sending the portfolio rebalances failed")
            if market == "stocks":
                try:
                    from app.alpaca import after_stocks_run

                    after_stocks_run(ctx.conn)  # Alpaca paper trading, when on with "send automatically"
                except Exception:  # noqa: BLE001 - never fails the run
                    log.exception("Alpaca: sending the BUYs failed")
        finally:
            ctx.conn.close()
            del ctx, summary
            give_memory_back()

    def start(self, market: Market) -> bool:
        lock = self._locks[market]
        if not lock.acquire(blocking=False):
            return False

        def target():
            try:
                self._work(market)
            except Exception:  # noqa: BLE001 - recorded in runs table by the pipeline
                log.exception("run failed for %s", market)
            finally:
                lock.release()

        threading.Thread(target=target, name=f"run-{market}", daemon=True).start()
        return True

    def running(self) -> dict[str, bool]:
        return {m: lock.locked() for m, lock in self._locks.items()}


MAX_RUNS_PER_SESSION = 3


def catch_up(runner, conn, now: datetime) -> list[str]:
    started = []
    for market in MARKETS:
        last = db.last_ok_run(conn, market)
        session = last_completed_session(market, now)
        stale = last is None or last["session_date"] < session
        # a run that skipped many symbols (e.g. rate limits) is tried again, at most 3 runs per session
        incomplete = (not stale and bool(((last.get("summary") or {}).get("bars") or {}).get("incomplete"))
                      and db.runs_for_session(conn, market, session) < MAX_RUNS_PER_SESSION)
        if (stale or incomplete) and runner.start(market):
            started.append(market)
    return started


def _trading_day(day) -> bool:
    return len(_nyse().schedule(start_date=day, end_date=day)) > 0


def _stocks_job(runner: Runner) -> None:
    if _trading_day(datetime.now(NY).date()):
        runner.start("stocks")


def next_run(job) -> datetime | None:
    """When a job really does something next: the stocks run is skipped on days New York is closed."""
    at = getattr(job, "next_run_time", None)
    for _ in range(10):
        if at is None or job.id != "stocks" or _trading_day(at.astimezone(NY).date()):
            break
        at = job.trigger.get_next_fire_time(at, at + timedelta(seconds=1))
    return at


def _catch_up_job(runner, conn_factory: Callable) -> None:

    conn = conn_factory()
    try:
        catch_up(runner, conn, datetime.now(UTC))
    finally:
        conn.close()


def _trial_job(conn_factory: Callable, store) -> None:
    if not get_param("trial.enabled") or os.environ.get("TV2_DEMO") == "1":
        return
    from app.engine.trial.engine import tick
    conn = conn_factory()
    try:
        tick(conn, store)
    except Exception:  # noqa: BLE001 - the trial never disturbs the app
        log.exception("live trial: tick failed")
    finally:
        conn.close()


def _alerts_job(conn_factory: Callable, store=None) -> None:
    from app import alerts
    conn = conn_factory()
    try:
        alerts.stuck(conn)
        if store is not None:
            alerts.weekly(conn, store)
        alerts.deliver(conn)                    # what waited for the morning, or for ntfy to answer again
    except Exception:  # noqa: BLE001
        log.exception("waiting alerts could not be sent")
    finally:
        conn.close()


def _backup_job(data, conn_factory: Callable) -> None:
    from app import alerts, backup
    try:
        backup.daily(data, datetime.now(UTC))
    except Exception as e:  # noqa: BLE001 - tried again in an hour; Admin → Health shows how old the last one is
        log.exception("the daily backup failed")
        try:
            with closing(conn_factory()) as conn:
                alerts.no_backup(conn, data, str(e))
        except Exception:  # noqa: BLE001
            log.exception("the alert about the backup could not be sent")


def setup_scheduler(runner: Runner, conn_factory: Callable, store=None) -> BackgroundScheduler:
    # a busy minute may delay a job: the default would skip it after one second
    sched = BackgroundScheduler(job_defaults={"misfire_grace_time": 45, "coalesce": True})
    s, c = get_param("schedule.stocks"), get_param("schedule.crypto")
    sched.add_job(_stocks_job, CronTrigger(day_of_week="mon-fri", hour=s["hour"], minute=s["minute"],
                                           timezone=s["timezone"]), args=[runner], id="stocks")
    sched.add_job(runner.start, CronTrigger(hour=c["hour"], minute=c["minute"], timezone=c["timezone"]),
                  args=["crypto"], id="crypto")
    # Recovers sessions whose scheduled run was skipped (e.g. another run was still in progress).
    sched.add_job(_catch_up_job, IntervalTrigger(hours=1), args=[runner, conn_factory], id="catch_up")
    sched.add_job(_alerts_job, IntervalTrigger(minutes=10), args=[conn_factory, store], id="alerts")
    if store is not None:
        if os.environ.get("TV2_DEMO") != "1":
            sched.add_job(_backup_job, IntervalTrigger(hours=1), args=[store.root.parent, conn_factory], id="backup",
                          next_run_time=datetime.now(UTC) + timedelta(minutes=2))
        # every minute of the New York day (short days included), and once the coins' day has been downloaded
        ny = "America/New_York"
        sched.add_job(_trial_job, CronTrigger(day_of_week="mon-fri", hour="9-16", minute="*", second=4, timezone=ny),
                      args=[conn_factory, store], id="trial")
        sched.add_job(_trial_job, CronTrigger(minute="7,27,47", second=30, timezone="UTC"), args=[conn_factory, store], id="trial_coins")
    return sched


def reschedule(sched) -> None:
    """Apply current schedule settings to the running scheduler's jobs."""
    s, c = get_param("schedule.stocks"), get_param("schedule.crypto")
    sched.reschedule_job("stocks", trigger=CronTrigger(day_of_week="mon-fri", hour=s["hour"],
                                                       minute=s["minute"], timezone=s["timezone"]))
    sched.reschedule_job("crypto", trigger=CronTrigger(hour=c["hour"], minute=c["minute"],
                                                       timezone=c["timezone"]))
