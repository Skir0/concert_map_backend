from datetime import datetime, timezone

from app.services.events import _add_three_months


def test_add_three_months_handles_shorter_month():
    value = datetime(2026, 1, 31, tzinfo=timezone.utc)

    assert _add_three_months(value) == datetime(
        2026,
        4,
        30,
        tzinfo=timezone.utc,
    )
