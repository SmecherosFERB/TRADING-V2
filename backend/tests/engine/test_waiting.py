"""No list of trades from half-downloaded or old prices (a first start, or an update after weeks)."""
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from app.config import set_overrides
from app.engine import portfolio_track as pt
from app.store import BarStore


def bars(n, end, freq="B"):
    c = np.linspace(100, 120, n)
    return pd.DataFrame({k: c for k in ("open", "high", "low", "close")} | {"volume": 1e6}, pd.date_range(end=end, periods=n, freq=freq, name="date"))


@pytest.fixture
def store(tmp_path):
    s = BarStore(tmp_path)
    for x in pt.core_symbols()["stocks"]:
        s.save("stocks", x, bars(300, "2026-12-22"))
    for x in ("BTC", "ETH"):
        s.save("crypto", x, bars(400, "2026-12-21", "D"))
    yield s
    set_overrides({})


def test_the_last_check_is_the_end_of_the_last_full_week():
    at = lambda *x: datetime(*x, tzinfo=UTC)  # noqa: E731
    assert pt._last_check("core_book", at(2026, 12, 23, 15)) == date(2026, 12, 18)
    assert pt._last_check("core_book", at(2026, 12, 24, 17)) == date(2026, 12, 18)
    assert pt._last_check("core_book", at(2026, 12, 24, 19)) == date(2026, 12, 24)      # half day before Christmas: the week is over
    assert pt._last_check("core_book", at(2026, 12, 28, 12)) == date(2026, 12, 24)
    assert pt._last_check("crypto_trend", at(2026, 12, 27, 23)) == date(2026, 12, 20)
    assert pt._last_check("crypto_trend", at(2026, 12, 28, 1)) == date(2026, 12, 27)


def test_nothing_waits_when_every_price_is_there(store):
    assert pt.waiting(store, datetime(2026, 12, 23, 15, tzinfo=UTC)) == {}


def test_waits_for_a_symbol_that_was_never_downloaded(store):
    store.path("stocks", "DBC").unlink()
    store.path("crypto", "ETH").unlink()
    late = pt.waiting(store, datetime(2026, 12, 23, 15, tzinfo=UTC))
    assert late == {"core_book": "Core book: no prices yet for DBC, ETH", "crypto_trend": "Fast crypto trend: no prices yet for ETH"}
    assert pt.decision(store, "core_book") is None and pt.decision(store, "crypto_trend") is None    # nothing wrong is written down either
    set_overrides({"strategies.crypto_trend.assets.ETH": False})
    assert "crypto_trend" not in pt.waiting(store, datetime(2026, 12, 23, 15, tzinfo=UTC))


def test_waits_when_a_weekly_check_was_missed(store):
    late = pt.waiting(store, datetime(2026, 12, 28, 12, tzinfo=UTC))
    assert "2026-12-22" in late["core_book"] and "2026-12-21" in late["crypto_trend"]


def test_waits_when_one_fund_or_coin_stopped_updating(store):
    """SPY is new, gold isn't: decided on the old price, the trades would be wrong without a word."""
    at = datetime(2026, 12, 23, 15, tzinfo=UTC)
    store.save("stocks", "GLD" if "GLD" in pt.core_symbols()["stocks"] else "DBC", bars(300, "2026-12-15"))
    store.save("crypto", "ETH", bars(400, "2026-12-10", "D"))
    late = pt.waiting(store, at)
    assert "2026-12-15" in late["core_book"] and "ETH (2026-12-10)" in late["core_book"] and "ETH (2026-12-10)" in late["crypto_trend"]
    assert pt.decision(store, "core_book") is None and pt.decision(store, "crypto_trend") is None


def test_on_friday_evening_the_core_book_takes_the_coins_of_thursday(store):
    for x in pt.core_symbols()["stocks"]:
        store.save("stocks", x, bars(300, "2026-12-18"))
    for x in ("BTC", "ETH"):
        store.save("crypto", x, bars(400, "2026-12-17", "D"))
    assert "core_book" not in pt.waiting(store, datetime(2026, 12, 18, 21, 30, tzinfo=UTC))
    assert pt.decision(store, "core_book")[0] == "2026-12-18"


def test_a_price_that_cannot_be_right_holds_the_list_back(store):
    at = datetime(2026, 12, 23, 15, tzinfo=UTC)
    b = bars(300, "2026-12-22")
    b.iloc[-1, b.columns.get_loc("close")] = 12.0                 # a slipped decimal point
    store.save("stocks", "VNQ", b)
    assert pt.waiting(store, at)["core_book"] == "Core book: a price that looks wrong for VNQ (12 on 2026-12-22)"
    assert pt.decision(store, "core_book") is None and "crypto_trend" not in pt.waiting(store, at)


def test_a_real_crash_does_not(store):
    c = bars(400, "2026-12-21", "D")
    c.iloc[-1, c.columns.get_loc("close")] *= 0.56                # Ethereum on 12 March 2020
    store.save("crypto", "ETH", c)
    b = bars(300, "2026-12-22")
    b.iloc[-1, b.columns.get_loc("close")] *= 0.80                # property funds in November 2008
    store.save("stocks", "VNQ", b)
    assert pt.waiting(store, datetime(2026, 12, 23, 15, tzinfo=UTC)) == {}


def test_in_christmas_week_the_check_is_thursdays_early_close():
    at = lambda x: datetime.fromisoformat(x).replace(tzinfo=UTC)  # noqa: E731
    assert pt._last_check("core_book", at("2026-12-24T17:00")).isoformat() == "2026-12-18"      # still open
    for t in ("2026-12-24T19:00", "2026-12-25T15:00", "2026-12-28T15:00"):
        assert pt._last_check("core_book", at(t)).isoformat() == "2026-12-24"


def test_says_when_the_next_close_brings_a_new_check():
    at = lambda x: datetime.fromisoformat(x).replace(tzinfo=UTC)  # noqa: E731
    soon = lambda x: {k: d.isoformat() for k, d in pt.checked_next(at(x)).items()}  # noqa: E731
    assert soon("2026-12-22T15:00") == {}                                         # a Tuesday
    assert soon("2026-12-23T15:00") == {}                                         # Wednesday, still a day to go
    assert soon("2026-12-23T22:00") == {"core_book": "2026-12-24"}                # Wednesday evening: Thursday ends the holiday week
    assert soon("2026-12-24T17:00") == {"core_book": "2026-12-24"}
    assert soon("2026-12-24T19:00") == {}                                         # checked: this list is the new one
    assert soon("2026-12-27T10:00") == {"crypto_trend": "2026-12-27"}             # coins are checked when Sunday ends (UTC)
    assert soon("2026-12-28T10:00") == {}
    assert soon("2027-01-08T15:00") == {"core_book": "2027-01-08"}                # an ordinary Friday
