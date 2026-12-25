"""Do cheap stocks earn more? Portfolios of cheap US stocks since 1963, dead companies included (Ken French's data library).

The rule was committed before the first run: docs/superpowers/specs/2026-12-23-new-edges-program.md, "Undervalued stocks finder".
Usage: uv run python scripts/value_lab.py   (downloads the files; writes app/research/value_test.json)
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import pandas as pd
import requests

URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/{}_CSV.zip"
OUT = Path(__file__).resolve().parents[1] / "app" / "research" / "value_test.json"
COST, COST_STRONG = 0.005 / 12, 0.025 / 12                 # a year of trading, taken off month by month; momentum changes every month
PERIODS = {"1963–1989": ("1963-07", "1989-12"), "1990–2006": ("1990-01", "2006-12"), "2007–now": ("2007-01", None)}
VERSIONS = ("cheap", "profitable", "strong_too")
EUROPE = {"1990–2006": ("1990-07", "2006-12"), "2007–now": ("2007-01", None)}
RECENT = "2024-01"                                         # only shown next to the periods, no part of the rule
CHEAP_AND_PROFITABLE = ["BM4 OP4", "BM4 OP5", "BM5 OP4", "HiBM HiOP"]


def table(name: str, title: str = "") -> pd.DataFrame:
    """The first monthly table under `title`, in fractions; months without a value are left empty."""
    z = zipfile.ZipFile(io.BytesIO(requests.get(URL.format(name), timeout=60).content))
    lines = z.read(z.namelist()[0]).decode("latin-1").splitlines()
    head = next(i for i, line in enumerate(lines) if line.startswith(",") and (not title or lines[i - 1].strip().startswith(title)))
    rows = []
    for line in lines[head + 1:]:
        if not re.match(r"\s*\d{6}\s*,", line):
            break
        rows.append([x.strip() for x in line.split(",")])
    d = pd.DataFrame(rows, columns=["month", *[c.strip() for c in lines[head].split(",")[1:]]]).set_index("month").astype(float)
    d.index = pd.PeriodIndex([f"{m[:4]}-{m[4:]}" for m in d.index], freq="M")
    return d.where(d > -99) / 100


def returns() -> pd.DataFrame:
    """Monthly returns after costs: the versions, the market and T-bills."""
    f = table("F-F_Research_Data_Factors")
    tenth = {n: table(f"Portfolios_Formed_on_{n}", "Value Weight Returns -- Monthly")["Hi 10"] for n in ("E-P", "CF-P", "BE-ME")}
    both = table("25_Portfolios_BEME_OP_5x5", "Average Value Weighted Returns -- Monthly")[CHEAP_AND_PROFITABLE]
    cheap, strong = pd.DataFrame(tenth).mean(axis=1, skipna=False) - COST, table("10_Portfolios_Prior_12_2")["Hi PRIOR"] - COST_STRONG
    d = pd.DataFrame({"cheap": cheap, "strong_too": (cheap + strong) / 2, "profitable": both.mean(axis=1) - COST,
                      "market": f["Mkt-RF"] + f["RF"], "bills": f["RF"]})
    return d["1963-07":].dropna()


def europe() -> pd.DataFrame:
    """The large European companies with the most book value for their price, next to the European market, in dollars."""
    f = table("Europe_3_Factors")
    d = pd.DataFrame({"cheap": table("Europe_6_Portfolios_ME_BE-ME", "Average Value Weighted Returns -- Monthly")["BIG HiBM"] - COST, "market": f["Mkt-RF"] + f["RF"], "bills": f["RF"]})
    return d["1990-07":].dropna()


def figures(r: pd.Series, bills: pd.Series) -> dict:
    grown, over = (1 + r).cumprod(), r - bills
    return {"year": round(float(grown.iloc[-1] ** (12 / len(r)) - 1), 4), "sharpe": round(float(over.mean() / over.std() * 12**0.5), 2),
            "worst": round(float((grown / grown.cummax().clip(lower=1) - 1).min()), 3)}


def windows(d: pd.DataFrame, name: str, years: int) -> float:
    """In how many stretches of that many years it ended ahead of the market."""
    g = (1 + d[[name, "market"]]).cumprod()
    then = g.shift(12 * years).fillna({name: 1.0, "market": 1.0}).iloc[12 * years - 1:]
    ratio = g.iloc[12 * years - 1:] / then
    return round(float((ratio[name] > ratio["market"]).mean()), 3)


def main() -> None:
    d = returns()
    out = {"from": str(d.index[0]), "to": str(d.index[-1]), "source": "Kenneth R. French Data Library", "cost_year": 0.005, "periods": {}, "whole": {}, "ahead": {}}
    for label, (a, b) in {**PERIODS, "whole": ("1963-07", None)}.items():
        x = d[a:b]
        row = {n: figures(x[n], x["bills"]) for n in (*VERSIONS, "market")}
        if label == "whole":
            out["whole"] = row
        else:
            out["periods"][label] = row
    out["recent"] = {"from": RECENT, **{n: figures(d[RECENT:][n], d[RECENT:]["bills"]) for n in (*VERSIONS, "market")}}
    for n in VERSIONS:
        out["ahead"][n] = {str(y): windows(d, n, y) for y in (1, 5, 10, 20)}
        last = out["periods"]["2007–now"]
        out.setdefault("passed", {})[n] = all(p[n]["sharpe"] > p["market"]["sharpe"] for p in out["periods"].values()) and last[n]["year"] > last["market"]["year"]
    e = europe()
    periods = {label: {n: figures(e[a:b][n], e[a:b]["bills"]) for n in ("cheap", "market")} for label, (a, b) in EUROPE.items()}
    now = periods["2007–now"]
    out["europe"] = {"from": str(e.index[0]), "to": str(e.index[-1]), "periods": periods, "whole": {n: figures(e[n], e["bills"]) for n in ("cheap", "market")},
                     "ahead": windows(e, "cheap", 10), "passed": all(p["cheap"]["sharpe"] > p["market"]["sharpe"] for p in periods.values()) and now["cheap"]["year"] > now["market"]["year"]}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
