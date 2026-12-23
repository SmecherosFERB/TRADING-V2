"""Price cross-check against a second, independent source (2026-12-23)."""
import pandas as pd

from app.engine.crosscheck import TOLERANCE, compare_closes


def s(vals, start="2026-12-14"):
    return pd.Series(vals, index=pd.bdate_range(start, periods=len(vals)), dtype=float)


def test_closes_that_agree_pass_and_a_wrong_close_is_named_with_its_date_and_gap():
    ok = compare_closes(s([100, 101, 102, 103, 104, 105]), s([100.2, 101, 102.1, 103, 104, 105.1]), tol=TOLERANCE["stocks"])
    assert ok["checked"] == 5 and ok["bad"] == []
    bad = compare_closes(s([100, 101, 102, 103, 104, 105]), s([100, 101, 102, 103, 104, 99]), tol=TOLERANCE["stocks"])
    assert bad["bad"] == [{"date": "2026-12-21", "ours": 105.0, "other": 99.0, "diff_pct": 6.06}]


def test_only_days_both_sources_have_are_compared_and_too_little_overlap_says_so():
    r = compare_closes(s([100, 101, 102]), s([101, 102], start="2026-12-15"), tol=0.01)
    assert r["checked"] == 2 and r["bad"] == []          # Dec 15–16 only (the second source lacks Dec 14)
    assert compare_closes(s([100]), s([], start="2026-12-15"), tol=0.01)["checked"] == 0


def test_stocks_fall_back_to_alpaca_market_data_when_stooq_refuses(monkeypatch):
    import app.engine.crosscheck as cc
    from app.config import set_overrides

    monkeypatch.setattr("app.providers.stocks.fetch_stooq", lambda sym, start: (_ for _ in ()).throw(ValueError("refused")))
    calls = []

    class Resp:
        status_code = 200

        @staticmethod
        def json():
            return {"bars": [{"t": "2026-12-21T05:00:00Z", "c": 601.5}, {"t": "2026-12-22T05:00:00Z", "c": 603.25}]}

    def fake_get(url, headers=None, params=None, timeout=None):
        calls.append((url, headers, params))
        return Resp()

    monkeypatch.setattr(cc.requests, "get", fake_get)
    set_overrides({"alpaca.key_id": "KEY", "alpaca.secret": "SECRET"})
    try:
        closes = cc.second_opinion("stocks", "SPY")
    finally:
        set_overrides({})
    url, headers, params = calls[0]
    assert url == "https://data.alpaca.markets/v2/stocks/SPY/bars" and params["feed"] == "iex" and params["timeframe"] == "1Day"
    assert headers["APCA-API-KEY-ID"] == "KEY" and list(closes) == [601.5, 603.25]
    import pytest
    with pytest.raises(ValueError):                                       # no keys: no second opinion, said plainly
        cc.second_opinion("stocks", "SPY")
