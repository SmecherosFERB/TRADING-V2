import re
from pathlib import Path

import pytest
import responses

from app.providers import base, filings

FIX = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(autouse=True)
def _clear():
    base.STATUS.clear()


@responses.activate
def test_parse_fixture():
    responses.add(responses.GET, re.compile(r"https://api\.nasdaq\.com/api/company/ABSI/sec-filings.*"),
                  body=(FIX / "nasdaq_filings.json").read_text())
    out = filings.fetch_filings("ABSI")
    assert {"form": "S-3ASR", "filed": "2026-11-12", "period": None} in out
    assert any(f["form"] == "424B5" and f["filed"] == "2026-06-24" for f in out)
    assert out == sorted(out, key=lambda f: f["filed"], reverse=True)


@responses.activate
def test_shape_change_raises():
    responses.add(responses.GET, re.compile(r"https://api\.nasdaq\.com/.*"), json={"data": None})
    with pytest.raises((TypeError, KeyError)):
        filings.fetch_filings("ABSI")
