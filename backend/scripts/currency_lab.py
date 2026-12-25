"""The plan and SPY counted in euros and lei, and whether hedging the dollar helped a European (spec 2026-12-23, "The dollar, seen from Europe").

Usage: uv run python scripts/currency_lab.py   (downloads from Yahoo, the ECB's rates through frankfurter.dev, FRED)
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.expect_data import months  # noqa: E402

HEDGE_COST, SPLIT = 0.002, "2012-12"


def rates(currency: str, start: str) -> pd.Series:
    """Units of the currency for a dollar, the last ECB rate of each month."""
    r = requests.get(f"https://api.frankfurter.dev/v1/{start}..2026-12-24", params={"base": "USD", "symbols": currency}, timeout=60)
    r.raise_for_status()
    s = pd.Series({pd.Timestamp(d): v[currency] for d, v in r.json()["rates"].items()}).sort_index()
    return s.groupby(s.index.to_period("M")).last()


def fred(name: str) -> pd.Series:
    r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": name}, timeout=60)
    s = pd.read_csv(io.StringIO(r.text), index_col=0, parse_dates=True).iloc[:, 0]
    s = pd.to_numeric(s, errors="coerce").dropna() / 100
    s.index = s.index.to_period("M")
    return s


def summary(r: pd.Series, cash: pd.Series | None = None) -> dict:
    curve = (1 + r).cumprod()
    fall = (curve / curve.cummax().clip(lower=1) - 1).min()
    out = {"a_year": round(float(curve.iloc[-1] ** (12 / len(r)) - 1), 4), "worst_fall": round(float(fall), 4), "months": len(r)}
    if cash is not None:
        above = r - cash.reindex(r.index)
        out["sharpe"] = round(float(above.mean() / above.std() * 12**0.5), 2)
    return out


def main() -> None:
    m = months()
    usd = m[["core", "spy"]]
    out = {}
    for currency, start in (("EUR", "1999-01-04"), ("RON", "2005-07-01")):
        fx = rates(currency, start)
        move = fx.pct_change().dropna()
        own = usd.add(1).mul(1 + move, axis=0).sub(1).dropna()
        out[currency] = {"from": str(own.index[0]), "to": str(own.index[-1]), "dollar_a_year": summary(move.reindex(own.index))["a_year"],
                         **{f"{k}_{n}": summary(x[k]) for k in ("core", "spy") for n, x in (("own", own), ("usd", usd.reindex(own.index)))}}
        if currency == "EUR":
            euro = (fred("IR3TIB01EZM156N").reindex(own.index).ffill() / 12)
            dollar = (fred("TB3MS").reindex(own.index).ffill() / 12)
            hedged = usd["core"].reindex(own.index) + euro - dollar - HEDGE_COST / 12
            halves = {"1999-2012": slice(None, SPLIT), "2013-2026": slice("2013-01", None)}
            out["hedge"] = {n: {"hedged": summary(hedged[h], euro), "unhedged": summary(own["core"][h], euro)} for n, h in halves.items()}
            ok = all(v["hedged"]["sharpe"] > v["unhedged"]["sharpe"] and v["hedged"]["worst_fall"] > v["unhedged"]["worst_fall"] for v in out["hedge"].values())
            out["hedge"]["recommended"] = ok
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
