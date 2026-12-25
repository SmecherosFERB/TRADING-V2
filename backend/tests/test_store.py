from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from app.store import BarStore, drop_incomplete, last_completed_session
from tests.factories import make_bars

NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")


def test_update_merges_incrementally(tmp_path):
    store = BarStore(tmp_path)
    full = make_bars([100 + i for i in range(103)], start="2026-01-01")
    store.save("stocks", "AAPL", full.iloc[:100])
    newer = full.iloc[93:].copy()
    corrected = newer.loc[newer.index[0], "close"] * 1.003  # small vendor correction (< 0.5%)
    newer.loc[newer.index[0], "close"] = corrected  # overlapping row gets replaced
    seen = {}

    def fetch(start):
        seen["start"] = start
        return newer, "yahoo"

    out = store.update("stocks", "AAPL", fetch, now=datetime(2026, 12, 1, 18, 0, tzinfo=NY))
    assert len(out) == 103
    assert out.loc[newer.index[0], "close"] == corrected
    assert seen["start"] == (full.index[99] - pd.Timedelta(days=5)).date()
    assert len(store.load("stocks", "AAPL")) == 103


def test_update_from_empty_passes_none(tmp_path):
    store = BarStore(tmp_path)
    seen = {}

    def fetch(start):
        seen["start"] = start
        return make_bars([1, 2, 3], start="2026-01-05"), "yahoo"

    store.update("crypto", "BTC", fetch, now=datetime(2026, 12, 1, tzinfo=UTC))
    assert seen["start"] is None


def test_symbol_with_dot_is_safe_filename(tmp_path):
    store = BarStore(tmp_path)
    store.save("stocks", "BRK.B", make_bars([1, 2]))
    assert (tmp_path / "stocks" / "BRK_B.parquet").exists()
    assert store.load("stocks", "BRK.B") is not None


def test_drop_incomplete_stocks_before_close():
    df = make_bars([1, 2, 3], start="2026-11-27", freq="D")  # 27, 28, 29... use explicit index
    df.index = pd.DatetimeIndex(["2026-11-27", "2026-11-30", "2026-12-01"], name="date")
    before = drop_incomplete(df, "stocks", datetime(2026, 12, 1, 15, 0, tzinfo=NY))
    after = drop_incomplete(df, "stocks", datetime(2026, 12, 1, 16, 30, tzinfo=NY))
    assert before.index[-1] == pd.Timestamp("2026-11-30")
    assert after.index[-1] == pd.Timestamp("2026-12-01")


def test_drop_incomplete_crypto_today_utc():
    df = make_bars([1, 2, 3], start="2026-11-29", freq="D")
    out = drop_incomplete(df, "crypto", datetime(2026, 12, 1, 0, 10, tzinfo=UTC))
    assert out.index[-1] == pd.Timestamp("2026-11-30")


def test_last_completed_session_skips_weekend_and_holiday():
    assert last_completed_session("stocks", datetime(2026, 12, 5, 12, 0, tzinfo=NY)) == date(2026, 12, 4)
    assert last_completed_session("stocks", datetime(2026, 12, 25, 10, 0, tzinfo=NY)) == date(2026, 12, 24)
    assert last_completed_session("stocks", datetime(2026, 12, 1, 16, 10, tzinfo=NY)) == date(2026, 11, 30)
    assert last_completed_session("stocks", datetime(2026, 12, 1, 16, 20, tzinfo=NY)) == date(2026, 12, 1)
    assert last_completed_session("crypto", datetime(2026, 12, 1, 0, 30, tzinfo=UTC)) == date(2026, 11, 30)


def test_split_in_overlap_triggers_full_refetch_and_records_factor(tmp_path):
    store = BarStore(tmp_path)
    old = make_bars([100 + i * 0.1 for i in range(100)], start="2026-01-01")
    store.save("stocks", "AAA", old)
    adjusted = old.copy()
    adjusted[["open", "high", "low", "close"]] /= 4  # vendor re-adjusted history after a 4:1 split
    calls = []

    def fetch(start):
        calls.append(start)
        return (adjusted if start is None else adjusted[adjusted.index >= pd.Timestamp(start)]), "yahoo"

    out = store.update("stocks", "AAA", fetch, now=datetime(2026, 12, 1, 18, 0, tzinfo=NY))
    assert calls[0] is not None and calls[-1] is None
    assert out["close"].iloc[0] == adjusted["close"].iloc[0]
    assert abs(store.adjustments[("stocks", "AAA")] - 0.25) < 1e-9


def test_a_small_dividend_readjusts_the_whole_history(tmp_path):
    """A T-bill fund pays 0.3% a month: if the old bars keep their scale, the history shows a loss instead of interest."""
    store = BarStore(tmp_path)
    old = make_bars([91.0 + 0.012 * i for i in range(40)], start="2026-01-01")
    store.save("stocks", "BIL", old.iloc[:39])
    paid = old.copy()
    paid.loc[paid.index[:37], ["open", "high", "low", "close"]] *= 0.9967           # the payout falls inside the overlap
    out = store.update("stocks", "BIL", lambda start: (paid if start is None else paid[paid.index >= pd.Timestamp(start)], "yahoo"),
                       now=datetime(2026, 12, 1, 18, 0, tzinfo=NY))
    assert out["close"].tolist() == paid["close"].tolist()
    assert store.adjustments[("stocks", "BIL")] == pytest.approx(0.9967)


def test_a_history_marked_stale_is_downloaded_again_in_full(tmp_path):
    store = BarStore(tmp_path)
    good = make_bars([100.0] * 30, start="2026-01-01")
    bad = good.copy()
    bad.iloc[:10] *= 1.02
    store.save("stocks", "SPY", bad)
    store.stale_history.add(("stocks", "SPY"))
    last = good.index[-1].date()
    fetch = lambda start: (good if start is None else good[good.index >= pd.Timestamp(start)], "yahoo")  # noqa: E731
    out = store.update("stocks", "SPY", fetch, now=datetime(2026, 12, 1, 18, 0, tzinfo=NY), session=last)
    assert out["close"].iloc[0] == 100 and not store.stale_history and not store.adjustments


def test_no_refetch_when_overlap_matches(tmp_path):
    store = BarStore(tmp_path)
    full = make_bars([100 + i for i in range(50)], start="2026-01-01")
    store.save("stocks", "AAA", full.iloc[:45])
    calls = []

    def fetch(start):
        calls.append(start)
        return full[full.index >= pd.Timestamp(start)], "yahoo"

    store.update("stocks", "AAA", fetch, now=datetime(2026, 12, 1, 18, 0, tzinfo=NY))
    assert len(calls) == 1 and ("stocks", "AAA") not in store.adjustments


def test_update_skips_the_request_when_the_cache_has_the_session(tmp_path):
    store = BarStore(tmp_path)
    store.save("stocks", "AAPL", make_bars([100 + i for i in range(10)], start="2026-11-17"))   # ends Fri Nov 28
    calls = []
    out = store.update("stocks", "AAPL", lambda start: calls.append(start) or (None, "x"),
                       now=datetime(2026, 12, 1, 18, 0, tzinfo=NY), session=date(2026, 11, 28))
    assert calls == [] and len(out) == 10 and store.last_source == {("stocks", "AAPL"): "up to date"}


def test_a_price_file_is_read_once_until_it_changes(tmp_path, monkeypatch):
    store, bars = BarStore(tmp_path), make_bars([1.0, 2.0, 3.0])
    reads, read = [], pd.read_parquet
    monkeypatch.setattr(pd, "read_parquet", lambda p: reads.append(p) or read(p))
    store.save("stocks", "SPY", bars)
    first = store.load("stocks", "SPY")
    first["close"] = 0.0                                  # what a caller does to its copy stays there
    assert store.load("stocks", "SPY")["close"].tolist() == bars["close"].tolist() and len(reads) == 1
    store.save("stocks", "SPY", bars.assign(close=9.0))
    assert store.load("stocks", "SPY")["close"].iloc[0] == 9.0 and len(reads) == 2
    store.path("stocks", "SPY").unlink()
    assert store.load("stocks", "SPY") is None


@pytest.mark.parametrize("damage", [lambda whole: b"", lambda whole: whole[: len(whole) // 2], lambda whole: b"\0" * len(whole)])
def test_a_price_file_cut_short_by_a_power_failure_is_downloaded_again(tmp_path, damage):
    bars = make_bars([100 + i for i in range(50)], start="2026-01-01")
    BarStore(tmp_path).save("stocks", "SPY", bars)
    store = BarStore(tmp_path)
    p = store.path("stocks", "SPY")
    p.write_bytes(damage(p.read_bytes()))
    assert store.load("stocks", "SPY") is None
    asked = []

    def fetch(start):
        asked.append(start)
        return bars, "yahoo"

    out = store.update("stocks", "SPY", fetch, now=datetime(2026, 12, 1, 18, 0, tzinfo=NY))
    assert asked == [None] and len(out) == 50 == len(store.load("stocks", "SPY"))


def test_a_short_history_from_a_backup_exchange_does_not_erase_the_older_years(tmp_path):
    store = BarStore(tmp_path)
    full = make_bars([100 + i for i in range(200)], start="2026-01-01")
    store.save("crypto", "BTC", full)
    other = full.copy()
    other.iloc[-2, other.columns.get_loc("close")] *= 1.01                     # another exchange, one close off by 1%

    def fetch(start):
        return (other.iloc[-60:] if start is None else other.iloc[-6:]), "ccxt_kraken"

    out = store.update("crypto", "BTC", fetch, now=datetime(2027, 6, 1, tzinfo=UTC))
    assert len(out) == 200 and out.index.is_monotonic_increasing and out.index.is_unique
    assert out["close"].iloc[0] == pytest.approx(100) and out["close"].iloc[-2] == pytest.approx(full["close"].iloc[-2] * 1.01)
