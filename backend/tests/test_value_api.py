from datetime import UTC, datetime, timedelta

import pytest
import requests
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import db
from app.providers import figures
from app.value_api import Companies, make_value_router
from tests.engine.test_value import Prices, company

NOW = datetime(2026, 12, 28, 15, tzinfo=UTC)
ROWS = [company(f"C{i:02}", worth=(10 + i) * 1e9, whole_value=(12 + i) * 1e9) for i in range(20)]


class Source:
    def __init__(self):
        self.asked, self.down = 0, False

    def __call__(self, *_):
        self.asked += 1
        if self.down:
            raise requests.ConnectionError("no answer")
        return ROWS


def test_figures_are_asked_for_twice_a_day_and_kept_for_when_the_source_is_down(tmp_path):
    source = Source()
    c = Companies(tmp_path / "figures.json", source)
    c.get(NOW)
    c.get(NOW + timedelta(hours=11))
    assert source.asked == 1
    source.down = True
    _, at = c.get(NOW + timedelta(hours=13))
    c.get(NOW + timedelta(hours=13, minutes=5))                 # not hammered
    assert at == NOW and source.asked == 2
    d, at = Companies(tmp_path / "figures.json", source).get(NOW + timedelta(days=2))          # after a restart
    assert at == NOW and len(d) == 20


def test_without_figures_it_says_so_and_a_damaged_file_is_no_problem(tmp_path):
    (tmp_path / "figures.json").write_text("{")
    source = Source()
    source.down = True
    with pytest.raises(HTTPException) as e:
        Companies(tmp_path / "figures.json", source).get(NOW)
    assert e.value.status_code == 503


def test_the_page_gets_the_list_first_and_any_company_by_its_symbol(tmp_path):
    def conn():
        c = db.connect(tmp_path / "t.db")
        yield c
        c.close()

    app = FastAPI()
    app.include_router(make_value_router(conn, Prices(), Companies(tmp_path / "f.json", Source())))
    c = TestClient(app)
    d = c.get("/api/value").json()
    assert [r["listed"] for r in d["rows"][:6]] == [1, 2, 3, 4, 5, None] and len(d["rows"]) == d["compared"] == 20
    assert d["test"]["passed"]["cheap"] is False and d["followed"]["lists"] == []
    one = c.get("/api/value/c00").json()
    assert one["symbol"] == "C00" and one["cheap"] == 100 and one["listed"] == 1
    assert c.get("/api/value/SPY").status_code == 404


def test_the_answer_of_the_source_is_read_by_our_names(monkeypatch):
    theirs = {"name": "ABC", "is_primary": True, "close": 12, "sector": None, "market_cap_basic": float("nan")}
    sent = {}

    class Answer:
        def json(self):
            return {"data": [{"d": [theirs.get(c) for c in figures.COLUMNS.values()]}] * 600}

    monkeypatch.setattr(figures.http, "post", lambda url, json: sent.update(json) or Answer())
    r = figures.fetch(5, 1e9)[0]
    assert r["symbol"] == "ABC" and r["primary"] is True and r["price"] == 12.0 and r["sector"] == "" and r["worth"] is None
    assert len(sent["columns"]) == len(figures.COLUMNS)
