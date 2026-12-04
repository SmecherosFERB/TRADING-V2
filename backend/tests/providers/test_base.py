import pandas as pd
import pytest

from app.providers import base


def setup_function():
    base.STATUS.clear()


def _boom():
    raise RuntimeError("down")


def test_first_ok_falls_back_and_records_status():
    df = pd.DataFrame({"close": [1.0]})
    result, name = base.first_ok([("a", _boom), ("b", lambda: df)])
    assert name == "b"
    assert result is df
    assert base.STATUS["a"].ok is False
    assert "down" in base.STATUS["a"].last_error
    assert base.STATUS["b"].ok is True
    assert base.STATUS["b"].last_success is not None


def test_first_ok_treats_empty_frame_as_failure():
    df = pd.DataFrame({"close": [2.0]})
    _, name = base.first_ok([("a", lambda: pd.DataFrame()), ("b", lambda: df)])
    assert name == "b"
    assert base.STATUS["a"].ok is False


def test_first_ok_all_fail_raises_source_error():
    with pytest.raises(base.SourceError) as e:
        base.first_ok([("a", _boom), ("b", _boom)])
    assert "a" in str(e.value) and "b" in str(e.value)


def _http_error(status):
    import requests

    r = requests.Response()
    r.status_code = status
    return requests.HTTPError(f"{status} error", response=r)


def test_breaker_skips_a_rate_limited_source_then_tries_again(monkeypatch):
    base.BREAKERS.clear()
    clock = [1000.0]
    monkeypatch.setattr(base, "_mono", lambda: clock[0])
    calls = []

    def limited():
        calls.append("a")
        raise _http_error(429)

    df = pd.DataFrame({"close": [1.0]})
    for _ in range(base.BREAKER_FAILURES):
        assert base.first_ok([("a", limited), ("b", lambda: df)])[1] == "b"
    assert len(calls) == base.BREAKER_FAILURES
    assert base.first_ok([("a", limited), ("b", lambda: df)])[1] == "b"
    assert len(calls) == base.BREAKER_FAILURES                     # skipped while cooling down
    clock[0] += base.BREAKER_COOLDOWN + 1
    base.first_ok([("a", lambda: df), ("b", lambda: df)])
    assert base.BREAKERS["a"].failures == 0                         # tried again and recovered


def test_symbol_specific_failures_do_not_trip_the_breaker():
    base.BREAKERS.clear()
    df = pd.DataFrame({"close": [1.0]})

    def missing():
        raise _http_error(404)

    for _ in range(base.BREAKER_FAILURES + 2):
        base.first_ok([("a", missing), ("b", lambda: df)])
    for _ in range(base.BREAKER_FAILURES + 2):
        base.first_ok([("a", lambda: pd.DataFrame()), ("b", lambda: df)])
    assert not base.breaker_open("a")


def test_source_level_refusals_trip_the_breaker():
    base.BREAKERS.clear()
    df = pd.DataFrame({"close": [1.0]})

    def blocked():
        raise _http_error(451)     # e.g. Binance from a blocked region

    for _ in range(base.BREAKER_FAILURES):
        base.first_ok([("binance", blocked), ("mirror", lambda: df)])
    assert base.breaker_open("binance")
