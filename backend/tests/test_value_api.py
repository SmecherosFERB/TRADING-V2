from datetime import UTC, datetime, timedelta

import pytest
import requests
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import db
from app.engine import value
from app.providers import figures
from app.value_api import Companies, make_value_router
from tests.engine.test_value import Prices, abroad, company

NOW = datetime(2026, 12, 28, 15, tzinfo=UTC)
ROWS = [company(f"C{i:02}", worth=(10 + i) * 1e9, whole_value=(12 + i) * 1e9) for i in range(20)]


EUROPEAN = [abroad("EL.RO"), abroad("TINY.RO", worth=0.3e9, whole_value=0.31e9, volume=2_000.0), *(abroad(f"G{i}.DE", "Germany", "EUR", 1.1, worth=(3 + i) * 1e9) for i in range(4))]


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
    app.include_router(make_value_router(conn, Prices(), {
        "us": Companies(tmp_path / "f.json", Source()), "europe": Companies(tmp_path / "e.json", lambda *_: EUROPEAN, value.EUROPE)}))
    c = TestClient(app)
    d = c.get("/api/value").json()
    assert [r["listed"] for r in d["rows"][:6]] == [1, 2, 3, 4, 5, None] and len(d["rows"]) == d["compared"] == 20
    assert d["test"]["passed"]["cheap"] is False and d["followed"]["lists"] == []
    one = c.get("/api/value/c00").json()
    assert one["symbol"] == "C00" and one["cheap"] == 100 and one["listed"] == 1
    assert c.get("/api/value/SPY").status_code == 404
    e = c.get("/api/value?region=europe").json()
    assert e["region"] == "europe" and e["places"] == ["Germany", "Romania"] and e["compared"] == 6 and d["places"] == []
    ro = c.get("/api/value?region=europe&place=Romania").json()
    assert ro["compared"] == 6 and [r["symbol"] for r in ro["rows"] if r["listed"] is None] == ["TINY.RO"]
    assert c.get("/api/value/el.ro").json()["currency"] == "RON" and c.get("/api/value/NONE.RO").status_code == 404


def test_the_answer_of_the_source_is_read_by_our_names(monkeypatch):
    theirs = {"name": "ABC", "is_primary": True, "close": 12, "sector": None, "market_cap_basic": float("nan")}
    sent = {}

    class Answer:
        def json(self):
            return {"data": [{"d": [theirs.get(c) for c in figures.COLUMNS.values()]}] * 600}

    monkeypatch.setattr(figures.http, "post", lambda url, json: sent.update(json) or Answer())
    r = figures.fetch("us", 5, 1e9)[0]
    assert r["symbol"] == "ABC" and r["primary"] is True and r["price"] == 12.0 and r["sector"] == "" and r["worth"] is None
    assert len(sent["columns"]) == len(figures.COLUMNS)


@pytest.mark.parametrize(("theirs", "place", "ours"), [("NOVO_B", "denmark", "NOVO-B.CO"), ("BP.", "uk", "BP.L"), ("BT.A", "uk", "BT-A.L"), ("TLV", "romania", "TLV.RO"), ("SAP", "germany", "SAP.DE")])
def test_european_symbols_are_written_as_the_price_source_writes_them(theirs, place, ours):
    assert figures.yahoo(theirs, place) == ours


def test_european_companies_come_with_their_exchange(monkeypatch):
    theirs = {"name": "EL", "market": "romania", "currency": "RON", "is_primary": True}

    class Answer:
        def json(self):
            return {"data": [{"d": [theirs.get(c) for c in figures.EUROPE_COLUMNS.values()]}] * 600}

    monkeypatch.setattr(figures.http, "post", lambda url, json: Answer())
    r = figures.fetch("europe", 0, 1e8)[0]
    assert (r["symbol"], r["place"], r["currency"]) == ("EL.RO", "Romania", "RON")
