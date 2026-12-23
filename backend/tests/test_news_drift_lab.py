"""The split repair of the news-drift test: raw prices, where a split and a news gap look alike."""
import numpy as np
import pandas as pd
import pytest

from scripts.news_drift_lab import TEST_TICKERS, events, repair, replay, split_factor


@pytest.mark.parametrize(("before", "first", "volume", "want"), [
    (499.0, 127.6, 4.5, 4.0),        # Apple 2020: 4 for 1
    (100.0, 50.5, 2.1, 2.0),
    (100.0, 50.0, 20.0, 1.0),        # a real crash: volume explodes
    (1.0, 10.1, 0.1, 0.1),           # reverse 1 for 10
    (10.0, 20.0, 30.0, 1.0),         # a biotech doubling on news
    (100.0, 97.0, 1.0, 1.0)])
def test_split_or_news(before, first, volume, want):
    assert split_factor(before, first, volume) == pytest.approx(want)


def stock(n=140, event=80):
    d = pd.bdate_range("2024-01-01", periods=n)
    c = np.full(n, 100.0)
    c[event:] = 112.0
    o = c.copy()
    o[event] = 108.0
    v = np.full(n, 1e6)
    v[event] = 5e6
    return pd.DataFrame({"ticker": "X", "d": d, "o": o, "h": c, "l": c, "c": c, "v": v, "dv": v * c, "id": "X#0"})


def test_a_split_is_repaired_and_an_event_is_found_and_traded_the_next_day():
    raw = stock()
    raw.loc[100:, ["o", "h", "l", "c"]] /= 4
    raw.loc[100:, "v"] *= 4
    df = repair(raw).assign(id="X#0")
    assert df["c"].iloc[-1] == pytest.approx(112.0)
    ev = events(df)
    assert list(ev["d"]) == [df["d"].iloc[80]]
    ret, trades = replay(df, ev, pd.Series(0.0, df["d"]), cost=0.0)
    assert len(trades) == 1 and trades["ret"].iloc[0] == pytest.approx(0.0) and trades["days"].iloc[0] == 40
    assert ret.abs().sum() == pytest.approx(0.0, abs=1e-9)     # bought at 112 after the jump, not before it


def test_the_exchanges_fake_symbols_are_left_out():
    names = pd.Series(["ZVZZT", "ZVZZ.T", "ZXZZ.T", "ZWZZ.T#2", "NTEST.A", "ZTST", "ZZ", "ZTS", "ZM", "TSLA"])
    assert names.str.match(TEST_TICKERS).tolist() == [True] * 6 + [False] * 4
