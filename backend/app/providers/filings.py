"""SEC filing lists (form type + date) from Nasdaq — the same official filings, no identity required."""
from __future__ import annotations

from datetime import datetime

from app.providers import http
from app.providers.base import record_failure, record_success

NASDAQ_FILINGS = "https://api.nasdaq.com/api/company/{sym}/sec-filings"
TIMEOUT = 5


def fetch_filings(symbol: str) -> list[dict]:
    """Latest SEC filings, newest first. Raises on any shape change (callers treat it as unavailable)."""
    try:
        r = http.get(NASDAQ_FILINGS.format(sym=symbol.replace(".", "%5E")),
                     params={"limit": 100, "sortColumn": "filed", "sortOrder": "desc"},
                     headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"},
                     timeout=TIMEOUT, retries=0)
        rows = r.json()["data"]["rows"]
        if not rows:  # every listed company files regularly: an empty list means the source failed
            raise ValueError("empty filing list")
        out = [{"form": " ".join(str(x["formType"]).upper().split()),
                "filed": datetime.strptime(x["filed"], "%m/%d/%Y").date().isoformat(),
                "period": x.get("period") or None} for x in rows]
    except Exception as e:
        record_failure("nasdaq_filings", f"{symbol}: {e}")
        raise
    record_success("nasdaq_filings")
    return sorted(out, key=lambda f: f["filed"], reverse=True)
