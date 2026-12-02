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
