"""Undervalued stocks: how cheap every US or European company is, and whether it is sound.

The rule was written down before the first list (docs/superpowers/specs/2026-12-23-new-edges-program.md, "Undervalued stocks finder").
Buying cheap stocks beat the market from 1963 to 2006 and trailed it since, so the list is for the user's own research and no money of the plan follows it.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from app.providers.fx import in_dollars
from app.providers.look import is_foreign
from app.providers.stocks import fetch_yahoo_chart

log = logging.getLogger(__name__)

TEST = Path(__file__).resolve().parents[1] / "research" / "value_test.json"


@dataclass(frozen=True)
class Region:
    """Who is compared (share price, whole company, traded in a day; dollars), and who can be on the list of twenty."""
    name: str
    min_price: float
    min_worth: float
    min_traded: float
    list_worth: float
    list_traded: float
    beside: str                    # the fund its lists are followed next to


US = Region("us", 5.0, 1e9, 5e6, 1e9, 5e6, "SPY")
EUROPE = Region("europe", 0.0, 1e8, 5e4, 5e8, 1e6, "VGK")
REGIONS = {r.name: r for r in (US, EUROPE)}
THIN = 1e6                         # dollars a day; below it an order moves the price
LISTED, PER_SECTOR = 20, 5
PEERS = 10                         # companies an industry needs to be compared with; otherwise the whole sector is
MAX_DEBT, MAX_SALES_FALL, MIN_PIOTROSKI = 4.0, -10.0, 5
OLD_FIGURES = 200                  # days since the quarter they are from
JUDGED = 12                        # months before the lists are judged
FINANCE = "Finance"
MEASURES = ("operating_yield", "cash_yield", "profit_yield", "book_yield")
CHECKS = {
    "profit": "Made a profit, in the last 12 months and in the last full year",
    "cash": "Took in more cash than it spent",
    "earns": "Earns more on what it owns than half of the others",
    "debt": f"Debt it could pay off with {MAX_DEBT:.0f} years of earnings before interest and tax (EBITDA)",
    "sales": "Sales not down by more than 10% in a year",
    "piotroski": f"At least {MIN_PIOTROSKI} of the 9 points of the Piotroski health score",
}


@lru_cache(maxsize=1)
def test() -> dict:
    return json.loads(TEST.read_text(encoding="utf-8"))


def _share(top: pd.Series, bottom: pd.Series) -> pd.Series:
    return top / bottom.where(bottom > 0)


def _dollars(d: pd.DataFrame) -> pd.Series:
    """What one unit of each share's currency is in dollars: the middle of what the companies' own worth says."""
    if "currency" not in d:
        return pd.Series(1.0, index=d.index)
    return (d["worth"] / (d["price"] * d["shares"])).groupby(d["currency"]).transform("median")


def rate(rows: list[dict], region: Region = US) -> pd.DataFrame:
    """Every company big and traded enough, with its measures, cheap rank (0–100), checks and the price its peers would give it."""
    d = pd.DataFrame(rows)
    d["traded"] = d["price"].astype(float) * d["volume"].astype(float) * _dollars(d)
    d = d[d["primary"] & (d["kind"] == "common") & (d["price"] >= region.min_price) & (d["worth"] >= region.min_worth) & (d["traded"] >= region.min_traded)]
    d = d.sort_values("traded", ascending=False).drop_duplicates(["name", "worth"]).drop_duplicates("symbol").set_index("symbol")
    if "place" not in d:
        d["place"], d["currency"] = "United States", "USD"
    numbers = [c for c in d.columns if c not in ("name", "sector", "industry", "country", "primary", "kind", "exchange", "place", "currency")]
    d[numbers] = d[numbers].astype(float)
    fin = d["sector"] == FINANCE
    operating = d["operating"].fillna(d["operating_plain"])
    # a company can have more cash than it is worth on the exchange: its business then costs next to nothing, not less than nothing
    business = np.maximum(d["whole_value"], 0.05 * d["worth"])
    usual_profit = d[["profit", "profit_year"]].min(axis=1, skipna=False)
    d["operating_yield"] = _share(operating, business).where(~fin)
    d["cash_yield"] = _share(d["free_cash"], d["worth"]).where(~fin)
    d["profit_yield"] = _share(usual_profit, d["worth"])
    d["book_yield"] = _share(d["book"], d["worth"])
    ranks = d[list(MEASURES)].rank(pct=True) * 100
    used = pd.DataFrame({m: (fin if m == "book_yield" else ~fin if m != "profit_yield" else True) for m in MEASURES}, index=d.index)
    d["cheap"] = ranks.where(used).mean(axis=1).where((ranks.notna() | ~used).all(axis=1))
    d["rising"] = (d["price"] > d["average_200"]) & (d["year"] > 0)            # the market has started to agree
    d["cheap_in_sector"] = d.groupby("sector")["cheap"].rank(pct=True) * 100

    middle = d["on_assets"].median()
    floor = d["on_assets"].where(fin).median()
    d["debt_years"] = (d["net_debt"] / d["ebitda"].where(d["ebitda"] > 0)).where(~fin)
    passes = pd.DataFrame({
        "profit": usual_profit > 0, "cash": d["free_cash"] > 0, "earns": d["on_assets"] >= np.where(fin, floor, middle),
        "debt": (d["net_debt"] <= 0) | (d["debt_years"] <= MAX_DEBT), "sales": d["sales_growth"] >= MAX_SALES_FALL, "piotroski": d["piotroski"] >= MIN_PIOTROSKI})
    known = pd.DataFrame({
        "profit": usual_profit.notna(), "cash": d["free_cash"].notna(), "earns": d["on_assets"].notna(), "debt": d["net_debt"].notna() & (d["ebitda"].notna() | (d["net_debt"] <= 0)),
        "sales": d["sales_growth"].notna(), "piotroski": d["piotroski"].notna()})
    asked = pd.DataFrame(True, index=d.index, columns=list(CHECKS))
    asked.loc[fin, ["cash", "debt"]] = False                                  # banks, insurers and property: these say nothing there
    asked.loc[fin & ~known["piotroski"], "piotroski"] = False                 # the source doesn't work it out for them
    said = passes.astype(object).where(known, "unknown").where(asked, None)
    d["checks"] = said.to_dict("records")
    d["sound"] = (passes | ~asked).all(axis=1) & d["cheap"].notna()
    d["can_list"] = d["sound"] & (d["worth"] >= region.list_worth) & (d["traded"] >= region.list_traded)

    counts = d["industry"].map(d["industry"].value_counts())
    d["peers"] = d["industry"].where((counts >= PEERS) & (d["industry"] != ""), d["sector"])
    d["peer_price"] = _peer_price(d, operating, business, usual_profit, fin)
    return d.sort_values(["cheap", "worth"], ascending=False)


def _peer_price(d: pd.DataFrame, operating: pd.Series, business: pd.Series, profit: pd.Series, fin: pd.Series) -> pd.Series:
    """The price at which it would cost what the middle one of its peers costs, by each measure; the middle of those."""
    usual = {m: d[m].where(d[m] > 0).groupby(d["peers"]).transform("median") for m in MEASURES}
    beside = business - d["worth"]                                            # debt that comes with the company, or cash
    worth = pd.DataFrame({
        "operating_yield": operating / usual["operating_yield"] - beside,
        "cash_yield": d["free_cash"] / usual["cash_yield"], "profit_yield": profit / usual["profit_yield"],
        "book_yield": (d["book"] / usual["book_yield"]).where(fin)})
    has = pd.DataFrame({"operating_yield": operating > 0, "cash_yield": d["free_cash"] > 0, "profit_yield": profit > 0, "book_yield": d["book"] > 0})
    worth = worth.where(has).where(d[list(MEASURES)].notna())
    price = worth.median(axis=1) / d["worth"] * d["price"]
    return price.where(price > 0)


def pick(d: pd.DataFrame) -> list[str]:
    """The cheapest sound ones, at most five from a sector."""
    out, by = [], {}
    for symbol, sector in d.loc[d["can_list"], "sector"].items():
        if by.get(sector, 0) < PER_SECTOR:
            out.append(symbol)
            by[sector] = by.get(sector, 0) + 1
        if len(out) == LISTED:
            break
    return out


def notes(r: pd.Series, today: date) -> list[str]:
    """What a buyer should know before anything else."""
    out = []
    if r["profit"] > 0 and r["profit_year"] > 0 and r["profit"] > 2 * r["profit_year"]:
        out.append("The profit of the last 12 months is more than twice that of the last full year: it may not come again. The lower one is used.")
    if r["sector"] != FINANCE and r["profit"] > 0 and r["free_cash"] > 0 and r["profit"] > 2 * r["free_cash"]:
        out.append("Less than half of its profit arrived as cash.")
    if r["year"] <= -30:
        out.append(f"The price fell {-r['year']:.0f}% in a year. Cheap stocks often get cheaper first, and sometimes for a good reason.")
    elif r["average_200"] > r["price"]:
        out.append("The price is below its average of the last 200 days: still falling out of favour.")
    if pd.notna(r["reports_on"]) and 0 <= (day := _day(r["reports_on"]) - today).days <= 14:
        out.append(f"Reports its results {'today' if not day.days else f'in {day.days} day' + 's' * (day.days > 1)}: the figures here can change then.")
    if pd.notna(r["quarter"]) and (today - _day(r["quarter"])).days > OLD_FIGURES:
        out.append(f"Its figures are from {_day(r['quarter']):%B %Y}: newer ones are not in yet.")
    if r["traded"] < THIN:
        out.append(f"Only about ${r['traded'] / 1e3:,.0f} thousand of it is traded a day: use a limit order, a large one moves the price.")
    if r["place"] != "United States" and r["industry"].startswith("Real Estate"):
        out.append("European accounting counts a rise in the value of its buildings as profit: here the book value says more than the profit.")
    if r["place"] == "United States" and r["country"] and r["country"] != "United States":
        out.append(f"A company from {r['country']}: other accounting rules, and tax on dividends may differ.")
    return out


def _day(seconds: float) -> date:
    return datetime.fromtimestamp(seconds, UTC).date()


def _number(x, digits: int) -> float | None:
    return round(float(x), digits) if x is not None and np.isfinite(x) else None


def row(d: pd.DataFrame, symbol: str, today: date, rank: int | None = None) -> dict:
    r = d.loc[symbol]
    return {
        "symbol": symbol, "name": r["name"], "sector": r["sector"], "industry": r["industry"], "country": r["country"], "place": r["place"], "currency": r["currency"], "price": _number(r["price"], 4),
        "worth": _number(r["worth"], 0), "cheap": _number(r["cheap"], 1), "cheap_in_sector": _number(r["cheap_in_sector"], 0), "sound": bool(r["sound"]), "rising": bool(r["rising"]), "listed": rank,
        **{m: _number(r[m], 4) for m in MEASURES}, "peers": r["peers"], "peer_price": _number(r["peer_price"], 2),
        "dividend": _number(r["dividend"], 2), "year": _number(r["year"], 1), "debt_years": _number(r["debt_years"], 1), "piotroski": _number(r["piotroski"], 0),
        "sales_growth": _number(r["sales_growth"], 1), "on_assets": _number(r["on_assets"], 1), "checks": r["checks"], "notes": notes(r, today)}


# the money a European exchange counts in, by the ending of its symbols; euros everywhere else
CURRENCY = {"L": "GBP", "SW": "CHF", "ST": "SEK", "OL": "NOK", "CO": "DKK", "WA": "PLN", "RO": "RON", "PR": "CZK", "BD": "HUF"}


# -- the lists of each month, followed next to SPY -------------------------------------------------------------------

DDL = """CREATE TABLE IF NOT EXISTS value_lists(month TEXT NOT NULL, symbol TEXT NOT NULL, name TEXT NOT NULL, rank INTEGER NOT NULL, bought_on TEXT NOT NULL,
  price REAL NOT NULL, PRIMARY KEY(month, symbol))"""


def symbols(conn, region: Region = US) -> set[str]:
    """Every stock a list is still followed by: their prices are downloaded with the market."""
    conn.execute(DDL)
    return {r[0] for r in conn.execute("SELECT DISTINCT symbol FROM value_lists") if _region(r[0]) is region}


def _region(symbol: str) -> Region:
    return EUROPE if is_foreign(symbol) else US


def followed_in_us(conn) -> set[str]:
    """What the run of the US market downloads for the lists."""
    return symbols(conn) | ({EUROPE.beside} if symbols(conn, EUROPE) else set())


def write_down(conn, d: pd.DataFrame, session: date, region: Region = US) -> bool:
    """The list of this month, once, never changed afterwards."""
    conn.execute(DDL)
    month = f"{session:%Y-%m}"
    listed = pick(d)
    if not listed or any(_region(r[0]) is region for r in conn.execute("SELECT symbol FROM value_lists WHERE month = ?", (month,))):
        return False
    conn.executemany("INSERT INTO value_lists VALUES (?,?,?,?,?,?)",
                     [(month, s, d.at[s, "name"], n, session.isoformat(), float(d.at[s, "price"])) for n, s in enumerate(listed, 1)])
    conn.commit()
    return True


def _since(store, symbol: str, day: str) -> float | None:
    """What it made from the close of that day to its last one, in dollars, dividends included."""
    abroad = is_foreign(symbol)
    b = store.load("europe" if abroad else "stocks", symbol)
    if b is None or b.empty:
        return None
    c = b["close"].dropna()
    if abroad and (c := in_dollars(store, c, CURRENCY.get(symbol.rsplit(".", 1)[1], "EUR"))) is None:
        return None
    then = c[:day]
    return None if then.empty or (pd.Timestamp(day) - then.index[-1]).days > 5 else float(c.iloc[-1] / then.iloc[-1] - 1)


def refresh_europe(conn, store, now: datetime, session: date, fetch=fetch_yahoo_chart) -> list[str]:
    """New daily prices of the European lists' stocks, in their own currency. Returns the ones that failed (their old prices stay)."""
    failed = []
    for symbol in sorted(symbols(conn, EUROPE)):
        try:
            store.update("europe", symbol, lambda start, s=symbol: (fetch(s, start or session - timedelta(days=30)), "yahoo"), now, session=session)
        except Exception as e:  # noqa: BLE001 - one stock must not stop the others
            log.warning("%s: no new price: %s", symbol, e)
            failed.append(symbol)
    return failed


def followed(conn, store, region: Region = US) -> dict:
    """Each month's list since it was written down, in equal parts, next to the region's fund over the same days."""
    conn.execute(DDL)
    lists: dict[str, list] = {}
    for r in conn.execute("SELECT * FROM value_lists ORDER BY month, rank"):
        if _region(r["symbol"]) is region:
            lists.setdefault(r["month"], []).append(r)
    out = []
    for month, rows in lists.items():
        day = rows[0]["bought_on"]
        made = {r["symbol"]: _since(store, r["symbol"], day) for r in rows}
        known = [v for v in made.values() if v is not None]
        out.append({"month": month, "on": day, "stocks": len(rows), "priced": len(known), "made": round(sum(known) / len(known), 4) if known else None,
                    "beside": None if (s := _since(store, region.beside, day)) is None else round(s, 4),
                    "symbols": [{"symbol": r["symbol"], "name": r["name"], "made": None if made[r["symbol"]] is None else round(made[r["symbol"]], 4)} for r in rows]})
    judged = [x for x in out if x["made"] is not None and x["beside"] is not None]
    return {"lists": out[::-1], "ahead": sum(x["made"] > x["beside"] for x in judged), "of": len(judged), "judged_after": JUDGED, "beside": region.beside}
