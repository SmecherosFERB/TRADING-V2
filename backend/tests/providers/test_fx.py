import os
import threading
import time
from datetime import date

import pandas as pd

from app.providers import fx
from app.store import BarStore


def test_rates_are_kept_and_the_second_source_steps_in(tmp_path, monkeypatch):
    store, asked = BarStore(tmp_path), []

    def broken(currency):
        asked.append(currency)
        raise ConnectionError("down")

    monkeypatch.setattr(fx, "_asked", {})
    monkeypatch.setattr(fx, "_ecb", broken)
    monkeypatch.setattr(fx, "_yahoo", broken)
    assert fx.rates(store, "RON") is None and fx.rates(store, "RON") is None and len(asked) == 2        # asked once, then left alone for a while
    assert fx.rates(store, "USD") is None and fx.rates(store, "../x") is None

    monkeypatch.setattr(fx, "_asked", {})
    monkeypatch.setattr(fx, "_yahoo", lambda c: pd.Series({date(2026, 12, 24): 5.0, date(2026, 12, 23): 4.9}))
    got = fx.rates(store, "RON")
    assert list(got.index) == [date(2026, 12, 23), date(2026, 12, 24)] and got.iloc[-1] == 5.0


def test_old_rates_are_shown_while_new_ones_are_fetched(tmp_path, monkeypatch):
    store = BarStore(tmp_path)
    monkeypatch.setattr(fx, "_asked", {})
    monkeypatch.setattr(fx, "_ecb", lambda c: pd.Series({date(2026, 12, 24): 5.0}))
    fx.rates(store, "RON")
    path = tmp_path / "fx" / "RON.csv"
    os.utime(path, (time.time() - 86400,) * 2)
    monkeypatch.setattr(fx, "_asked", {})
    answer = threading.Event()                                  # the source answers only after the page has been served
    monkeypatch.setattr(fx, "_ecb", lambda c: answer.wait(5) and pd.Series({date(2026, 12, 25): 6.0}))
    assert fx.rates(store, "RON").iloc[-1] == 5.0
    answer.set()
    for _ in range(100):
        if fx.rates(store, "RON").iloc[-1] == 6.0:
            break
        time.sleep(0.02)
    assert fx.rates(store, "RON").iloc[-1] == 6.0
