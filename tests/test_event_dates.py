from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app.api.events import parse_filter_datetime
from app.schemas.db_event import format_user_datetime


def test_parse_date_only_from_starts_at_midnight():
    parsed = parse_filter_datetime("2026-10-01")

    assert parsed == datetime(2026, 10, 1, tzinfo=timezone.utc)


def test_parse_date_only_to_ends_at_end_of_day():
    parsed = parse_filter_datetime("31.12.2026", end_of_day=True)

    assert parsed == datetime(
        2026,
        12,
        31,
        23,
        59,
        59,
        999999,
        tzinfo=timezone.utc,
    )


def test_parse_datetime_with_time_keeps_exact_value():
    parsed = parse_filter_datetime("2026-10-08 19:30")

    assert parsed == datetime(2026, 10, 8, 19, 30, tzinfo=timezone.utc)


def test_parse_european_date_with_time():
    parsed = parse_filter_datetime("08.10.2026 19:30")

    assert parsed == datetime(2026, 10, 8, 19, 30, tzinfo=timezone.utc)


def test_parse_rejects_invalid_value():
    with pytest.raises(HTTPException) as exc_info:
        parse_filter_datetime("not-a-date")

    assert exc_info.value.status_code == 422


def test_format_user_datetime_is_human_readable():
    value = datetime(2026, 10, 8, 19, 0, tzinfo=timezone.utc)

    assert format_user_datetime(value) == "08.10.2026 19:00"


def test_format_user_datetime_converts_to_utc():
    from datetime import timedelta

    value = datetime(
        2026,
        10,
        8,
        22,
        0,
        tzinfo=timezone(timedelta(hours=3)),
    )

    assert format_user_datetime(value) == "08.10.2026 19:00"
