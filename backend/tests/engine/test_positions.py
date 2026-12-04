import pytest

from app.engine.positions import position_metrics, positions_summary


def p(**kw):
    base = {"entry": 11.0, "initial_stop": 8.85, "stop": 8.85, "qty": 34, "status": "open", "opened_at": "2026-12-02",
            "exit_price": None, "closed_at": None}
    base.update(kw)
    return base


def test_metrics_use_position_entry_and_initial_stop():
    m = position_metrics(p(), last_close=13.15, today="2026-12-09")
    assert m["r_now"] == pytest.approx(1.0) and m["pnl_now"] == pytest.approx((13.15 - 11.0) * 34)
    assert m["days_held"] == 5  # trading days Dec 2 → Dec 9


def test_trailed_stop_keeps_initial_r():
    m = position_metrics(p(stop=12.0), last_close=13.15, today="2026-12-09")
    assert m["r_now"] == pytest.approx(1.0)


def test_closed_position_realised():
    m = position_metrics(p(status="closed", exit_price=8.80, closed_at="2026-12-05"), last_close=99, today="2026-12-09")
    assert m["r_now"] == pytest.approx((8.80 - 11.0) / 2.15, abs=1e-3) and m["pnl_now"] == pytest.approx(-2.2 * 34)


def test_summary():
    closed = [p(status="closed", exit_price=13.15, closed_at="2026-12-05"), p(status="closed", exit_price=8.85, closed_at="2026-12-05")]
    s = positions_summary(closed)
    assert s["n"] == 2 and s["win_rate"] == 0.5 and s["avg_r"] == pytest.approx(0.0) and s["total_pnl"] == pytest.approx(0.0)


import pandas as pd  # noqa: E402

from app.engine.positions import news_alerts, price_alerts  # noqa: E402
from tests.factories import make_bars  # noqa: E402


def bars_from(start, closes):
    b = make_bars(closes, spread=0.0)
    b.index = pd.bdate_range(start=start, periods=len(closes), name="date")
    return b


def P(**kw):
    base = {"market": "stocks", "symbol": "ABSI", "entry": 10.0, "initial_stop": 9.0, "stop": 9.0, "target": 12.0,
            "qty": 10, "opened_at": "2026-12-01", "status": "open"}
    base.update(kw)
    return base


def test_stop_hit_alert():
    b = bars_from("2026-12-01", [10.0, 10.2, 8.8, 9.5])  # Dec 3 low 8.8 ≤ stop 9
    a = price_alerts(P(), b, 20)
    assert [(x["kind"], x["key"], x["level"]) for x in a] == [("stop_hit", "2026-12-03 @ 9.0", "sell")]
    assert a[0]["text"].startswith("SELL — stop hit")


def test_entry_day_bar_is_ignored():
    b = bars_from("2026-12-01", [10.0, 10.2])
    b.iloc[0, b.columns.get_loc("low")] = 8.5  # the opening day's low is before the entry
    assert price_alerts(P(), b, 20) == []


def test_target_and_time_alerts():
    b = bars_from("2026-12-01", [10.0, 10.5, 12.3])
    assert [x["kind"] for x in price_alerts(P(), b, 20)] == ["target_hit"]
    long = bars_from("2026-12-01", [10.0] + [10.2] * 20)
    t = price_alerts(P(), long, 20)
    assert [x["kind"] for x in t] == ["time_limit"] and "20-day time limit" in t[0]["text"]


def test_news_alerts():
    from datetime import date

    filings = [{"form": "424B5", "filed": "2026-12-04", "period": None}, {"form": "424B5", "filed": "2026-11-20", "period": None}]
    news = [{"title": "SEC opens investigation into ABSI accounting", "link": "", "source": "x", "published": "2026-12-03T10:00:00+00:00"},
            {"title": "ABSI investigation closed last year", "link": "", "source": "x", "published": "2026-11-20T10:00:00+00:00"}]
    a = news_alerts(P(), filings, news, date(2026, 12, 8), date(2026, 12, 4))
    kinds = [(x["kind"], x["level"]) for x in a]
    assert ("offering", "sell") in kinds and ("bad_news", "review") in kinds and ("earnings", "review") in kinds
    off = next(x for x in a if x["kind"] == "offering")
    assert off["text"] == "SELL — share offering filed Dec 4 (424B5)" and off["key"] == "424B5 2026-12-04"
    assert sum(1 for x in a if x["kind"] == "bad_news") == 1  # the headline before the position opened is ignored
    assert "earnings on Tue Dec 8" in next(x for x in a if x["kind"] == "earnings")["text"]   # a date never goes stale
    assert news_alerts(P(), None, None, None, date(2026, 12, 4)) == []



def test_trailed_stop_only_checks_bars_after_the_change():
    b = bars_from("2026-12-01", [10.0, 10.1, 10.9, 12.5, 12.8])
    trailed = P(stop=12.0, stop_changed_at="2026-12-04", target=15.0)
    assert [x["kind"] for x in price_alerts(trailed, b, 20)] == []
    b2 = bars_from("2026-12-01", [10.0, 10.1, 10.9, 12.5, 12.8, 11.5])  # Dec 8 falls through 12
    hit = price_alerts(trailed, b2, 20)
    assert [x["kind"] for x in hit] == ["stop_hit"] and hit[0]["key"] == "2026-12-08 @ 12.0"


def test_target_alert_does_not_claim_2r():
    b = bars_from("2026-12-01", [10.0, 10.5, 12.3])
    t = price_alerts(P(), b, 20)[0]
    assert t["text"].startswith("SELL — target reached") and "2R" not in t["text"]


def test_short_metrics_and_stop_alert():
    s = P(entry=100.0, initial_stop=105.0, stop=105.0, target=90.0, direction="short")
    m = position_metrics(s, last_close=95.0, today="2026-12-09")
    assert m["r_now"] == pytest.approx(1.0) and m["pnl_now"] == pytest.approx(5.0 * 10)
    b = bars_from("2026-12-01", [100.0, 101.0, 106.0])  # Dec 3 high ≥ 105
    a = price_alerts(s, b, 20)
    assert [x["kind"] for x in a] == ["stop_hit"] and a[0]["text"].startswith("COVER — stop hit")


def test_short_target_alert():
    s = P(entry=100.0, initial_stop=105.0, stop=105.0, target=90.0, direction="short")
    b = bars_from("2026-12-01", [100.0, 95.0, 89.0])
    assert [x["kind"] for x in price_alerts(s, b, 20)] == ["target_hit"]


def test_partial_trail_alerts_in_order():
    pos_ = P(exit_mode="partial_trail")  # entry 10, stop 9, target 12
    rising = [10.0 + 0.1 * i for i in range(25)] + [12.5, 12.6]  # long run so EMA20 exists, then reaches 12
    b = bars_from("2026-11-01", rising)
    pos_ = {**pos_, "opened_at": b.index[24].date().isoformat()}
    kinds = [x["kind"] for x in price_alerts(pos_, b, 20)]
    assert kinds == ["half_target"]
    assert "SELL HALF" in price_alerts(pos_, b, 20)[0]["text"]
    falling = rising + [11.0, 10.4]  # later closes drop below EMA20 -> sell the rest
    b2 = bars_from("2026-11-01", falling)
    kinds2 = [x["kind"] for x in price_alerts(pos_, b2, 20)]
    assert kinds2[:2] == ["half_target", "trail_exit"]


def test_bad_news_does_not_alert_a_short():
    from datetime import date

    filings = [{"form": "424B5", "filed": "2026-12-04", "period": None}]
    news = [{"title": "SEC opens investigation into ABSI accounting", "link": "", "source": "x", "published": "2026-12-03T10:00:00+00:00"}]
    a = news_alerts(P(direction="short"), filings, news, date(2026, 12, 8), date(2026, 12, 4))
    assert [x["kind"] for x in a] == ["earnings"]


def test_alert_prices_keep_digits_for_cheap_coins():
    coin = P(market="crypto", symbol="PEPE", entry=0.00001, initial_stop=0.000009, stop=0.000009, target=0.000012)
    b = bars_from("2026-12-01", [0.00001, 0.0000102, 0.0000088])
    a = price_alerts(coin, b, 20)
    assert a[0]["kind"] == "stop_hit" and a[0]["text"] == "SELL — stop hit (low 0.0000088 on Dec 3, stop 0.000009)"


def test_partial_trail_rest_can_exit_on_the_half_fill_bar():
    pos_ = P(exit_mode="partial_trail")  # entry 10, stop 9, target 12
    closes = [10.0 + 0.1 * i for i in range(25)]
    b = bars_from("2026-11-01", closes + [9.5])
    b.iloc[-1, b.columns.get_loc("high")] = 12.5      # reaches the target intraday, closes below EMA20 the same day
    pos_ = {**pos_, "opened_at": b.index[24].date().isoformat()}
    kinds = [x["kind"] for x in price_alerts(pos_, b, 20)]
    assert kinds[:2] == ["half_target", "trail_exit"]


def test_chandelier_alert_ignores_stop_edits_and_counts_the_opening_day():
    base = P(exit_mode="chandelier", entry=10.0, initial_stop=8.0, stop=8.0, target=None)
    b = bars_from("2026-10-01", [10.0] * 30 + [11, 11.2, 11.1, 11.0, 10.8, 10.6, 10.4, 10.2])
    b.iloc[30, b.columns.get_loc("high")] = 14.0         # the opening day's high counts, as in the simulator
    opened = b.index[30].date().isoformat()
    a1 = [x for x in price_alerts({**base, "opened_at": opened}, b, 20) if x["kind"] == "trail_exit"]
    assert a1 and a1[0]["key"] == b.index[31].date().isoformat()
    edited = {**base, "opened_at": opened, "stop": 9.0, "stop_changed_at": b.index[31].date().isoformat()}
    a2 = [x for x in price_alerts(edited, b, 20) if x["kind"] == "trail_exit"]
    assert a2 and a2[0]["key"] == a1[0]["key"]           # editing the stop does not move the trailing exit
