from datetime import date

from app.engine.ahead import coming


def test_the_turn_of_the_year_with_european_funds():
    got = coming(date(2026, 12, 25), "european", {"core_book": "2026-12-31", "crypto_trend": "2026-12-27"},
                 [{"symbol": "ABSI", "day": "2026-12-30", "note": "Phase 1 data", "block": True}])
    assert [(x["on"], x["title"]) for x in got] == [
        ("2026-12-25", "New York and London closed"), ("2026-12-27", "Fast crypto trend check"), ("2026-12-28", "London closed"), ("2026-12-30", "ABSI: Phase 1 data"),
        ("2026-12-31", "Core book check"), ("2026-12-31", "London: a short day"), ("2027-01-01", "New York and London closed")]
    assert "from Monday, Jan 4" in got[4]["detail"]
    assert "from Monday, Dec 28" in got[1]["detail"]


def test_only_new_york_matters_with_us_funds_and_late_checks_wait():
    got = coming(date(2026, 12, 25), "us", {"core_book": "2027-01-20"}, [])
    assert [(x["on"], x["title"]) for x in got] == [("2026-12-25", "New York closed"), ("2027-01-01", "New York closed")]
