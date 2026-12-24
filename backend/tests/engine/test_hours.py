from datetime import UTC, datetime

import pytest

from app.engine.hours import trading_hours


@pytest.mark.parametrize(("funds", "now", "opens", "closes", "is_open", "early"), [
    ("us", "2026-12-24T17:00", "2026-12-24T14:30", "2026-12-24T18:00", True, True),            # Christmas Eve ends at 13:00 New York
    ("us", "2026-12-24T18:01", "2026-12-28T14:30", "2026-12-28T21:00", False, False),
    ("european", "2026-12-24T18:01", "2026-12-29T08:00", "2026-12-29T16:30", False, False),    # London rests on Monday too
    ("us", "2027-07-06T12:00", "2027-07-06T13:30", "2027-07-06T20:00", False, False),          # summer time
])
def test_the_session_open_now_or_the_next_one(funds, now, opens, closes, is_open, early):
    h = trading_hours(funds, datetime.fromisoformat(now).replace(tzinfo=UTC))
    assert (h["opens_at"][:16], h["closes_at"][:16], h["open"], h["early"]) == (opens, closes, is_open, early)
