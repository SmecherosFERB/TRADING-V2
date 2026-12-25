"""Undervalued stocks: the rule of the spec, on companies made up for it."""
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from app import db
from app.engine import value
from app.providers import fx
from app.store import BarStore

TODAY = date(2026, 12, 28)


def company(symbol: str, sector: str = "Retail Trade", industry: str = "Shops", **over) -> dict:
    return {"symbol": symbol, "name": f"{symbol} Inc.", "sector": sector, "industry": industry, "country": "United States", "primary": True, "kind": "common",
            "price": 50.0, "worth": 10e9, "volume": 1e6, "whole_value": 12e9, "profit": 0.5e9, "profit_year": 0.5e9, "operating": 0.8e9, "operating_plain": 0.8e9,
            "ebitda": 1e9, "free_cash": 0.5e9, "sales": 9e9, "sales_growth": 4.0, "book": 4e9, "net_debt": 2e9, "on_assets": 6.0, "piotroski": 6.0, "dividend": 1.0,
            "year": 5.0, "average_200": 48.0, "high_52w": 55.0, "reports_on": datetime(2027, 2, 20, tzinfo=UTC).timestamp(),
            "quarter": datetime(2026, 9, 30, tzinfo=UTC).timestamp()} | over


def market(*special: dict, n: int = 40) -> pd.DataFrame:
    """`n` ordinary companies, each a little dearer than the one before, and the special ones."""
    return value.rate([*(company(f"C{i:02}", worth=(10 + i) * 1e9, whole_value=(12 + i) * 1e9) for i in range(n)), *special])


def test_the_cheapest_is_the_one_that_costs_least_for_what_it_earns():
    d = market(company("LOW", worth=5e9, whole_value=6e9))
    assert d.index[0] == "LOW" and d.at["LOW", "cheap"] == pytest.approx(100) and d["cheap"].is_monotonic_decreasing
    assert d.at["LOW", "operating_yield"] == pytest.approx(0.8 / 6) and d.at["LOW", "cash_yield"] == pytest.approx(0.1)


def test_a_gain_that_came_once_does_not_make_a_company_cheap():
    d = market(company("ONCE", worth=12e9, whole_value=14e9, profit=6e9))
    assert d.at["ONCE", "profit_yield"] == pytest.approx(0.5 / 12)
    assert any("may not come again" in n for n in value.notes(d.loc["ONCE"], TODAY))


@pytest.mark.parametrize("over", [{"price": 4.9}, {"worth": 0.9e9}, {"volume": 50_000.0}, {"primary": False}, {"kind": "preferred"}])
def test_small_untraded_and_second_listings_are_left_out(over):
    assert "X" not in market(company("X", **over)).index


@pytest.mark.parametrize(("check", "over"), [
    ("profit", {"profit_year": -1.0}), ("profit", {"profit": -1.0}), ("cash", {"free_cash": -1.0}), ("earns", {"on_assets": 1.0}),
    ("debt", {"net_debt": 5e9}), ("debt", {"ebitda": -1.0}), ("sales", {"sales_growth": -11.0}), ("piotroski", {"piotroski": 4.0})])
def test_a_cheap_company_that_is_broken_is_not_listed_and_says_why(check, over):
    d = market(company("BAD", worth=3e9, whole_value=4e9, **over))
    assert not d.at["BAD", "sound"] and "BAD" not in value.pick(d)
    assert [k for k, v in d.at["BAD", "checks"].items() if v is not True] == [check]


@pytest.mark.parametrize(("check", "over"), [("cash", {"free_cash": None}), ("piotroski", {"piotroski": None}), ("sales", {"sales_growth": None}), ("profit", {"profit_year": None})])
def test_a_figure_nobody_has_is_not_known_and_not_a_pass(check, over):
    d = market(company("GAP", **over))
    assert d.at["GAP", "checks"][check] == "unknown" and not d.at["GAP", "sound"]


def test_banks_are_judged_by_profit_and_book_value_only():
    banks = [company(f"B{i:02}", "Finance", "Banks", on_assets=0.5 + i / 10, free_cash=-1e9, ebitda=None, operating=None, net_debt=50e9, piotroski=None, book=(5 + i) * 1e9) for i in range(12)]
    d = market(*banks)
    b = d.loc["B11"]
    assert b["checks"] == {"profit": True, "cash": None, "earns": True, "debt": None, "sales": True, "piotroski": None} and b["sound"]
    assert np.isnan(b["operating_yield"]) and not np.isnan(b["cheap"])
    assert d.at["B00", "checks"]["earns"] is False                              # against the other banks
    assert d.at["B11", "peers"] == "Banks" and d.at["B11", "peer_price"] > 0


def test_more_cash_than_the_company_costs_is_cheap_not_an_error():
    d = market(company("CASH", worth=10e9, whole_value=-3e9, net_debt=-13e9))
    assert d.at["CASH", "operating_yield"] == pytest.approx(0.8 / 0.5) and d.at["CASH", "sound"]


def test_rising_again_is_above_its_average_and_up_over_the_year():
    d = market(company("UP"), company("FELL", year=-3.0), company("BELOW", average_200=60.0), company("NEW", average_200=None, year=None))
    assert d["rising"][["UP", "FELL", "BELOW", "NEW"]].tolist() == [True, False, False, False]


def test_priced_like_its_peers():
    same = market(company("AVG", worth=29.5e9, whole_value=31.5e9))
    assert same.at["AVG", "peer_price"] == pytest.approx(50, rel=0.02)
    half = market(company("HALF", worth=14.75e9, whole_value=16.75e9))
    assert half.at["HALF", "peer_price"] == pytest.approx(100, rel=0.03)
    few = market(company("ODD", "Retail Trade", "Something rare"))
    assert few.at["ODD", "peers"] == "Retail Trade" and few.at["C01", "peers"] == "Shops"


def test_at_most_five_of_a_sector_and_twenty_in_all():
    rows = [company(f"{s[0]}{i:02}", s, s, worth=(5 + i) * 1e9, whole_value=(6 + i) * 1e9) for s in ("Alpha", "Beta", "Gamma", "Delta", "Epsilon") for i in range(12)]
    rows += [company("Z", "Alpha", "Alpha", worth=2e9, whole_value=2.5e9)]
    d = value.rate(rows)
    listed = value.pick(d)
    assert len(listed) == 20 and listed[0] == "Z" and d.loc[listed, "sector"].value_counts().max() == 5


def test_what_a_buyer_should_know_first():
    r = market(company("N", year=-45.0, free_cash=0.1e9, country="Israel", reports_on=datetime(2026, 12, 30, tzinfo=UTC).timestamp(), quarter=datetime(2026, 3, 31, tzinfo=UTC).timestamp())).loc["N"]
    said = " ".join(value.notes(r, TODAY))
    for part in ("fell 45% in a year", "Less than half of its profit arrived as cash", "in 2 days", "March 2026", "Israel"):
        assert part in said
    assert value.notes(market().loc["C05"], TODAY) == []


class Prices:
    def __init__(self, **closes):
        self.closes = closes

    def load(self, market, symbol):
        c = self.closes.get(symbol)
        return None if c is None else pd.DataFrame({"close": c}, index=pd.bdate_range("2026-12-28", periods=len(c)))


def test_a_list_is_written_down_once_a_month_and_followed_next_to_spy(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    d = market(company("LOW", worth=5e9, whole_value=6e9))
    assert value.symbols(conn) == set()
    assert value.write_down(conn, d, TODAY) and not value.write_down(conn, market(), date(2026, 12, 31))
    assert "LOW" in value.symbols(conn) and len(value.symbols(conn)) == 5                          # one sector: five
    got = value.followed(conn, Prices(LOW=[10.0, 11.0], C00=[10.0, 10.0], SPY=[100.0, 102.0]))
    first = got["lists"][0]
    assert (first["month"], first["stocks"], first["priced"], first["made"], first["beside"]) == ("2026-12", 5, 2, 0.05, 0.02)
    assert got["ahead"] == got["of"] == 1 and first["symbols"][0] == {"symbol": "LOW", "name": "LOW Inc.", "made": 0.1}
    conn.close()


def abroad(symbol: str, place: str = "Romania", currency: str = "RON", rate: float = 0.2, **over) -> dict:
    """The same company on a European exchange: 200 million shares, its price in the money of that exchange."""
    c = company(symbol, **over)
    return c | {"price": c["price"] / rate, "place": place, "currency": currency, "shares": c["worth"] / c["price"], "exchange": "X", "country": place}


def test_in_europe_prices_are_local_and_sizes_in_dollars():
    d = value.rate([*(abroad(f"C{i:02}.RO", worth=(10 + i) * 1e9, whole_value=(12 + i) * 1e9) for i in range(20)),
                    abroad("PENNY.L", "United Kingdom", "GBX", 0.0128, price=0.5, volume=1e7, worth=9e9, whole_value=11e9),
                    abroad("SMALL.RO", worth=0.2e9, whole_value=0.24e9, volume=2_000.0), abroad("NEVER.RO", volume=500.0)], value.EUROPE)
    assert d.at["C00.RO", "price"] == pytest.approx(250) and d.at["C00.RO", "traded"] == pytest.approx(50e6)
    assert "PENNY.L" in d.index and "NEVER.RO" not in d.index                    # a low price is normal there, no trading is not
    small = d.loc["SMALL.RO"]
    assert small["sound"] and "SMALL.RO" not in value.pick(d) and value.pick(d)[0] == "PENNY.L"
    said = value.notes(small, TODAY)
    assert said == ["Only about $100 thousand of it is traded a day: use a limit order, a large one moves the price."]


def test_two_classes_of_one_company_are_one_company():
    d = market(company("A.A", name="Same", worth=7e9), company("A.B", name="Same", worth=7e9, volume=2e6))
    assert "A.B" in d.index and "A.A" not in d.index


def test_europes_list_is_kept_apart_and_followed_in_dollars(tmp_path, monkeypatch):
    conn = db.connect(tmp_path / "t.db")
    d = value.rate([abroad("LOW.RO", worth=5e9, whole_value=6e9), *(abroad(f"C{i}.RO") for i in range(3))], value.EUROPE)
    assert value.write_down(conn, market(), TODAY) and value.write_down(conn, d, TODAY, value.EUROPE) and not value.write_down(conn, d, TODAY, value.EUROPE)
    assert "LOW.RO" in value.symbols(conn, value.EUROPE) and "LOW.RO" not in value.symbols(conn) and "VGK" in value.followed_in_us(conn)
    monkeypatch.setattr(fx, "rates", lambda store, currency: pd.Series([5.0, 4.0], index=[date(2026, 12, 28), date(2026, 12, 29)]))
    prices = Prices(**{"LOW.RO": [10.0, 10.0], "VGK": [50.0, 51.0]})
    got = value.followed(conn, prices, value.EUROPE)
    assert got["beside"] == "VGK" and got["lists"][0]["made"] == 0.25 and got["lists"][0]["beside"] == 0.02       # the leu rose, the price did not
    assert value.followed(conn, prices)["lists"][0]["stocks"] == 5
    conn.close()


def test_prices_of_the_european_lists_are_downloaded_and_one_failure_stops_nothing(tmp_path):
    conn, store = db.connect(tmp_path / "t.db"), BarStore(tmp_path / "bars")
    value.write_down(conn, value.rate([abroad("BAD.RO"), abroad("GOOD.RO", worth=11e9)], value.EUROPE), TODAY, value.EUROPE)

    def fetch(symbol, start):
        if symbol == "BAD.RO":
            raise ValueError("no answer")
        return pd.DataFrame({k: 10.0 for k in ("open", "high", "low", "close", "volume")}, index=pd.bdate_range(start, TODAY))

    assert value.refresh_europe(conn, store, datetime(2026, 12, 28, 22, tzinfo=UTC), TODAY, fetch) == ["BAD.RO"]
    assert store.load("europe", "GOOD.RO").index[-1].date() == TODAY
    conn.close()


def test_the_result_of_the_test_is_shown_as_it_was():
    t = value.test()
    assert t["europe"]["passed"] is False and t["europe"]["periods"]["2007–now"]["cheap"]["year"] < t["europe"]["periods"]["2007–now"]["market"]["year"]
    assert t["passed"] == {"cheap": False, "profitable": False, "strong_too": False}
    assert t["whole"]["cheap"]["year"] > t["whole"]["market"]["year"] and t["periods"]["2007–now"]["cheap"]["year"] < t["periods"]["2007–now"]["market"]["year"]
