"""Gold (XAU/USD spot) for Crypto Pro: live quotes become 15-minute candles; futures fill the warm-up and gaps."""
import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.pro.gold import BAR_MS, GoldFeed, parse_swissquote, parse_yahoo
from app.scheduler import Runner

T0 = 1_796_650_200_000  # a 15-minute boundary
H = 60 * 60 * 1000


class Clock:
    def __init__(self, ms):
        self.ms = ms

    def __call__(self):
        return self.ms / 1000


def feed(tmp_path, quotes, futures=None, clock=None):
    q = iter(quotes)
    return GoldFeed(tmp_path / "crypto_pro.db", fetch_quote=lambda: next(q), fetch_futures=lambda: futures or [],
                    clock=clock or Clock(T0))


def test_quotes_build_15_minute_spot_candles(tmp_path):
    clock = Clock(T0)
    f = feed(tmp_path, [(3770.0, 3770.6, T0 + 1000), (3772.0, 3772.6, T0 + 60_000), (3765.0, 3765.6, T0 + 120_000),
                        (3768.0, 3768.6, T0 + BAR_MS + 5000)], clock=clock)
    for _ in range(4):
        f.poll_once()
    bars = f.candles("15m", 10)
    assert [b[0] for b in bars] == [T0, T0 + BAR_MS]
    t, o, h, low, c, ticks = bars[0]
    assert (o, h, low, c, ticks) == (3770.3, 3772.3, 3765.3, 3765.3, 3)   # mid prices
    assert bars[1][1] == 3768.3


def test_the_same_quote_twice_is_one_tick(tmp_path):
    f = feed(tmp_path, [(3770.0, 3770.6, T0 + 1000), (3770.0, 3770.6, T0 + 1000)])
    f.poll_once()
    f.poll_once()
    assert f.candles("15m", 5)[0][5] == 1


def test_price_is_withheld_when_the_market_is_closed(tmp_path):
    clock = Clock(T0 + 1000)
    f = feed(tmp_path, [(3770.0, 3770.6, T0 + 1000)], clock=clock)
    f.poll_once()
    assert f.price()["price"] == pytest.approx(3770.3) and f.price()["open"] is True
    clock.ms = T0 + 10 * 60_000                                         # no new quote for 10 minutes (weekend)
    assert f.price()["price"] is None and f.price()["open"] is False


def test_futures_fill_the_warm_up_shifted_to_spot_but_never_replace_spot(tmp_path):
    futures = [(T0 - 3 * BAR_MS + i * BAR_MS, 3790.0, 3795.0, 3785.0, 3792.0) for i in range(4)]  # last one is forming
    futures.insert(3, (T0 - BAR_MS + 457_000, 3790.0, 3795.0, 3785.0, 3792.0))  # Yahoo's live bar: not on a boundary
    f = feed(tmp_path, [(3770.0, 3770.6, T0 + 1000)], futures=futures, clock=Clock(T0 + 2000))
    f.poll_once()
    f.backfill()
    bars = f.candles("15m", 10)
    assert [b[0] for b in bars] == [T0 - 3 * BAR_MS, T0 - 2 * BAR_MS, T0 - BAR_MS, T0]
    # basis = spot mid 3770.3 − last futures close 3792 = −21.7
    assert bars[0][4] == pytest.approx(3792.0 - 21.7) and bars[0][5] == 0
    assert bars[3][1] == pytest.approx(3770.3) and bars[3][5] == 1       # the spot candle was kept
    assert f.sources() == {"futures": 3, "spot": 1}


def test_one_hour_candles_are_built_from_15_minute_ones(tmp_path):
    futures = [(T0 - 8 * BAR_MS + i * BAR_MS, 100.0 + i, 101.0 + i, 99.0 + i, 100.5 + i) for i in range(8)]
    f = feed(tmp_path, [(100.0, 100.0, T0 + 1000)], futures=futures, clock=Clock(T0 + 2000))
    f.poll_once()
    f.backfill()
    hours = f.candles("1h", 10)
    first = next(b for b in hours if b[0] % H == 0 and b[0] >= T0 - 8 * BAR_MS)
    group = [b for b in f.candles("15m", 20) if first[0] <= b[0] < first[0] + H]
    assert first[1] == group[0][1] and first[4] == group[-1][4]
    assert first[2] == max(b[2] for b in group) and first[3] == min(b[3] for b in group)
    with pytest.raises(ValueError):
        f.candles("5m", 10)


def test_parsers():
    sq = [{"topo": {"platform": "X"}, "spreadProfilePrices": [
        {"spreadProfile": "premium", "bid": 3766.85, "ask": 3767.51},
        {"spreadProfile": "prime", "bid": 3766.86, "ask": 3767.50}], "ts": 1796651359769}]
    assert parse_swissquote(sq) == (3766.86, 3767.50, 1796651359769)
    y = {"chart": {"result": [{"timestamp": [1796650200, 1796651100],
                               "indicators": {"quote": [{"open": [1, None], "high": [2, 3], "low": [0.5, 1], "close": [1.5, 2]}]}}]}}
    assert parse_yahoo(y) == [(1796650200000, 1.0, 2.0, 0.5, 1.5)]       # incomplete bars dropped


def test_gold_api(tmp_path, monkeypatch):
    monkeypatch.setattr("app.pro.gold.fetch_swissquote", lambda: (3770.0, 3770.6, int(Clock(T0)() * 1000) + 1000))
    monkeypatch.setattr("app.pro.gold.fetch_gc_futures", lambda: [])
    monkeypatch.setattr("app.pro.gold.time.time", lambda: T0 / 1000 + 2)
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    p = client.get("/api/pro/gold/price").json()
    assert p["price"] == pytest.approx(3770.3) and p["source"] == "Swissquote XAU/USD spot"
    rows = client.get("/api/pro/gold/candles?interval=15m&limit=200").json()
    assert rows[-1][0] == T0 and rows[-1][4] == pytest.approx(3770.3)
    assert client.get("/api/pro/gold/candles?interval=5m").status_code == 400


def test_backfill_gets_a_quote_itself_and_retries_soon_after_a_failure(tmp_path):
    clock = Clock(T0 + 2000)
    futures = [(T0 - 2 * BAR_MS, 3790.0, 3795.0, 3785.0, 3792.0), (T0 - BAR_MS, 3790.0, 3795.0, 3785.0, 3792.0)]
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("Yahoo down")
        return futures
    f = GoldFeed(tmp_path / "g.db", fetch_quote=lambda: (3770.0, 3770.6, T0 + 1000), fetch_futures=flaky, clock=clock)
    f.maybe_backfill()                                  # no quote stored yet, and Yahoo fails
    assert f.price()["price"] == pytest.approx(3770.3)  # it fetched a quote itself
    assert f.sources().get("futures") is None
    clock.ms += 30_000
    f.maybe_backfill()                                  # too soon to retry
    assert calls["n"] == 1
    clock.ms += 40_000
    f.maybe_backfill()                                  # a minute later: retried
    assert f.sources()["futures"] == 2
