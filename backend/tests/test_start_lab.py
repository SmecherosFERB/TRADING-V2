"""The numbers under the first list of trades (TradesCard.tsx, README) are the ones the script computes."""
import json

import numpy as np
import pytest

from app.engine.expect import HISTORY
from scripts.start_lab import compare


def test_the_numbers_the_app_shows():
    r = compare(np.array(json.loads(HISTORY.read_text(encoding="utf-8"))["core"]))
    assert r["starts"] == 463 and round(r["ahead"], 2) == 0.67 and round(r["more"]) == 119
    assert round(r["worst_once"], -2) == -1800 and round(r["worst_parts"], -2) == -1300


def test_a_part_earns_only_from_the_month_it_goes_in():
    first = np.array([0.10] + [0.0] * 11)                       # everything happens in the first month
    r = compare(first)
    assert r["worst_once"] == pytest.approx(1000) and r["worst_parts"] == pytest.approx(1000 / 6)
